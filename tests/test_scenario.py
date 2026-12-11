"""forecast/scenario.py and its JavaScript twin publish/web/scenario_engine.js."""

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from scipy import stats

from forecast import conditional as fc
from forecast import scenario as sb

REPO = Path(__file__).resolve().parents[1]
JS = REPO / "publish" / "web" / "scenario_engine.js"


def _system(D=40, H=5, n=3, p=2, seed=1):
    rng = np.random.default_rng(seed)
    k = n * p + 1                                    # rows: lag-1 vars, ..., lag-p vars, constant
    B = rng.normal(scale=0.15, size=(D, k, n))       # (D, k rows, n equations)
    B[:, :n, :] += 0.5 * np.eye(n)
    beta = B.transpose(0, 2, 1).reshape(D, n * k)    # MacroPy layout: per equation, Fortran
    A = rng.normal(size=(D, n, n))
    sigma = A @ np.transpose(A, (0, 2, 1)) / n + np.eye(n) * 0.3
    hist = rng.normal(size=(p, n))
    return fc.bvar_system(beta, sigma, n_vars=n, n_lags=p, history=hist, horizon=H)


SPREAD = [1.0, 0.8, 0.8, 0.6, 0.6]                   # per step, H = 5


def _payload(D=40, H=5, n=3, seed=7, fixed=None, anchor_a=False, spread=None):
    m, M = fc.moving_average(_system(D, H, n))
    anchor = m[:, 0, n - 1] + 0.3
    cells = ({"a": m[:, 0, 0] - 0.2 + np.random.default_rng(seed).normal(scale=0.3, size=D)}
             if anchor_a else None)
    return sb.payload(m, M, anchor, order=["a", "b", "y"], target="y",
                      quarters=[f"Q{h}" for h in range(H)],
                      fixed=fixed if fixed is not None else [{"h": 0, "v": "b", "value": 0.5, "months": 2}],
                      user_vars=["a", "b"], seed=seed, every=1, anchor_cells=cells,
                      meta={"spread": spread} if spread else None)


def test_payload_thins_and_rounds():
    m, M = fc.moving_average(_system(D=20))
    p = sb.payload(m, M, m[:, 0, 2], order=["a", "b", "y"], target="y",
                   quarters=[f"Q{h}" for h in range(5)], fixed=[], user_vars=["a", "b"],
                   seed=1, every=10)
    assert p["n_draws"] == 2 and p["version"] == sb.VERSION
    assert len(p["theta"]) == 2 * 5 * 9 and len(p["m"]) == 2 * 15


def test_ncdf_matches_scipy():
    x = np.linspace(-40, 40, 400001)
    assert np.abs(sb.ncdf(x) - stats.norm.cdf(x)).max() < 1e-15


def test_simulated_paths_equal_the_waggoner_zha_solve_for_the_same_noise():
    p = _payload()
    eng = sb.Engine(p)
    user = {(2, "a"): 1.0, (3, "b"): -0.4}
    z = np.random.default_rng(5).standard_normal((eng.D, eng.H * eng.n))
    Y, _ = eng.solve(user, z=z)
    m = np.asarray(p["m"]).reshape(eng.D, eng.H, eng.n)
    M = sb.build_M(np.asarray(p["theta"]).reshape(eng.D, eng.H, eng.n, eng.n))
    cells, vals = eng.h0_conditions()
    sel = np.array(cells + [eng.cell(h, v) for (h, v) in user])
    c = np.column_stack([vals] + [np.full(eng.D, x) for x in user.values()])
    assert np.abs(Y - fc.conditional_solve((m, M), sel, c, z)).max() < 1e-9
    # the conditions hold exactly in every draw
    assert np.allclose(Y[:, 2, 0], 1.0) and np.allclose(Y[:, 0, 1], 0.5)
    assert np.allclose(Y[:, 0, 2], eng.anchor)
    # the moments are the zero-noise solve and the spread of the simulated one
    mu, sd, _ = eng.moments(user)
    Y0, _ = eng.solve(user, z=np.zeros_like(z))
    assert np.abs(mu - Y0.reshape(eng.D, -1)).max() < 1e-9
    many = np.stack([eng.solve(user, z=np.random.default_rng(s).standard_normal(z.shape))[0]
                     for s in range(4000)])                       # (S, D, H, n)
    emp = many.reshape(4000, eng.D, -1).std(axis=0)
    free = sd > 1e-6
    assert np.abs(emp[free] / sd[free] - 1).max() < 0.1
    assert np.all(sd[:, eng.cell(2, "a")] == 0) and np.all(sd[:, eng.cell(0, "y")] == 0)


def test_mixture_quantiles_match_simulation():
    p = _payload(D=30)
    eng = sb.Engine(p)
    user = {(1, "a"): 0.7}
    mu, sd, _ = eng.moments(user)
    qs = {"lo": 0.05, "med": 0.5, "hi": 0.95}
    exact = eng.quantiles(mu, sd, "y", qs)
    rng = np.random.default_rng(9)
    sims = np.concatenate([eng.solve(user, z=rng.standard_normal((eng.D, eng.H * eng.n)))[0]
                           for _ in range(2000)])                   # 60000 paths
    for k, q in qs.items():
        assert np.abs(np.quantile(sims[:, 1:, 2], q, axis=0) - exact[k][1:]).max() < 0.03
    # the anchored h0 is a set of point masses: the empirical quantile
    assert exact["med"][0] == pytest.approx(np.quantile(eng.anchor, 0.5))
    # a mixture quantile solves the mixture CDF
    j = eng.cell(3, "y")
    x = sb.mix_quantile(mu[:, j], sd[:, j], 0.2)
    assert np.mean(sb.ncdf((x - mu[:, j]) / sd[:, j])) == pytest.approx(0.2, abs=1e-11)


def test_observed_cells_cannot_be_scenario_inputs():
    eng = sb.Engine(_payload())
    with pytest.raises(ValueError, match="observed data"):
        eng.moments({(0, "b"): 1.0})


def test_plausibility_is_chi_square_under_the_model():
    """Scenario values drawn from the model's own conditional predictive give a
    d2 that is chi-square with q degrees of freedom, draw by draw."""
    p = _payload(D=1, fixed=[])
    eng = sb.Engine(p)
    rng = np.random.default_rng(3)
    cells0, _ = eng.h0_conditions()
    user_cells = [(1, "a"), (2, "a"), (3, "b")]
    S = eng.S[0]
    U = [eng.cell(h, v) for h, v in user_cells]
    # conditional distribution of the user cells given the anchor
    K00 = S[np.ix_(cells0, cells0)]
    Ku0 = S[np.ix_(U, cells0)]
    mu = eng.m[0, U] + Ku0 @ np.linalg.solve(K00, eng.anchor[:1] - eng.m[0, cells0])
    C = S[np.ix_(U, U)] - Ku0 @ np.linalg.solve(K00, Ku0.T)
    d2 = []
    for x in rng.multivariate_normal(mu, C, size=4000):
        _, _, d = eng.moments(dict(zip(user_cells, x)))
        d2.append(d[0])
    assert stats.kstest(d2, "chi2", args=(3,)).pvalue > 0.01


def test_tpn_quantile_reduces_to_the_normal_when_symmetric():
    assert sb.tpn_quantile(0.84134, 4.0, 1.0, 1.0) == pytest.approx(5.0, abs=1e-4)
    assert sb.tpn_quantile(0.5, 4.0, 1.0, 2.0) > 4.0          # right-skewed: median above mode


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.parametrize("spread", [None, SPREAD])
def test_javascript_engine_matches_python(tmp_path, spread):
    p = _payload(D=60, spread=spread)
    user = [{"h": 2, "v": "a", "value": 1.0}, {"h": 4, "v": "b", "value": -0.4},
            {"h": 0, "v": "b", "value": 9.0}]                 # observed: the data must win
    f = tmp_path / "p.json"
    f.write_text(json.dumps(p))
    qs = {"lo": 0.05, "med": 0.5, "hi": 0.95}
    script = f"""
const E = require({json.dumps(str(JS))});
const p = require({json.dumps(str(f))});
const e = new E.Engine(p);
const r = e.moments({json.dumps(user)});
console.log(JSON.stringify({{mu: Array.from(r.mu), sd: Array.from(r.sd), d2: Array.from(r.d2),
  q: r.q, qy: e.quantiles(r, {json.dumps(qs)}), qa: e.quantiles(r, {{m: 0.5}}, "a"),
  cdf: [-8, -1.3, 0, 0.4, 7.5].map(E.ncdf), sf: E.chi2sf(7.8147, 3)}}));
"""
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True,
                                    check=True).stdout)
    eng = sb.Engine(p)
    mu, sd, d2 = eng.moments({(2, "a"): 1.0, (4, "b"): -0.4})
    assert np.abs(np.asarray(out["mu"]).reshape(mu.shape) - mu).max() < 1e-9
    assert np.abs(np.asarray(out["sd"]).reshape(sd.shape) - sd).max() < 1e-9
    assert np.abs(np.asarray(out["d2"]) - d2).max() < 1e-9 and out["q"] == 2
    qy = eng.quantiles(mu, sd, "y", qs)
    for k in qs:
        assert np.abs(np.asarray(out["qy"][k]) - qy[k]).max() < 1e-8
    assert np.abs(np.asarray(out["qa"]["m"]) - eng.quantiles(mu, sd, "a", {"m": 0.5})["m"]).max() < 1e-8
    assert np.abs(np.asarray(out["cdf"]) - sb.ncdf(np.array([-8, -1.3, 0, 0.4, 7.5]))).max() < 1e-15
    assert out["sf"] == pytest.approx(0.05, abs=1e-4)


def test_per_draw_anchor_cells_are_always_on_conditions():
    """A second h0 cell pinned per draw (China at its satellite density) behaves
    exactly like the target's anchor: pinned in every draw, not a user input,
    and it moves the rest of the path through the draw's covariance."""
    p = _payload(D=30, anchor_a=True)
    assert p["version"] == sb.VERSION == 4 and p["anchor_cells"][0]["v"] == "a"
    eng = sb.Engine(p)
    cells, vals = eng.h0_conditions()
    assert cells[:2] == [eng.cell(0, "y"), eng.cell(0, "a")]
    mu, sd, d2 = eng.moments()
    a0 = eng.cell(0, "a")
    assert np.allclose(mu[:, a0], p["anchor_cells"][0]["values"]) and np.all(sd[:, a0] == 0)
    assert np.all(d2 == 0)                         # anchors are not the user's scenario
    with pytest.raises(ValueError):
        eng.moments({(0, "a"): 1.0})
    # the same draws without the anchor give a different h1 path
    mu0, _, _ = sb.Engine(_payload(D=30)).moments()
    assert np.abs(mu0[:, eng.cell(1, "y")] - mu[:, eng.cell(1, "y")]).max() > 1e-6


def test_javascript_engine_matches_python_with_anchor_cells(tmp_path):
    p = _payload(D=40, anchor_a=True)
    user = [{"h": 2, "v": "a", "value": 1.0}, {"h": 0, "v": "a", "value": 9.0}]  # h0 a is pinned
    f = tmp_path / "p.json"
    f.write_text(json.dumps(p))
    script = f"""
const E = require({json.dumps(str(JS))});
const p = require({json.dumps(str(f))});
const e = new E.Engine(p);
const r = e.moments({json.dumps(user)});
console.log(JSON.stringify({{mu: Array.from(r.mu), sd: Array.from(r.sd), d2: Array.from(r.d2), q: r.q}}));
"""
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True,
                                    check=True).stdout)
    mu, sd, d2 = sb.Engine(p).moments({(2, "a"): 1.0})
    assert np.abs(np.asarray(out["mu"]).reshape(mu.shape) - mu).max() < 1e-9
    assert np.abs(np.asarray(out["sd"]).reshape(sd.shape) - sd).max() < 1e-9
    assert np.abs(np.asarray(out["d2"]) - d2).max() < 1e-9 and out["q"] == 1


def test_combination_sd_matches_cell_sd_and_simulation():
    p = _payload(D=30)
    eng = sb.Engine(p)
    mu, sd, _ = eng.moments()
    a = np.zeros((eng.D, eng.H * eng.n))
    a[:, eng.cell(2, "y")] = 1.0
    assert np.allclose(eng.combination_sd(a), sd[:, eng.cell(2, "y")])
    # a sum across horizons: its sd carries the covariance the cells' sds ignore
    a[:, eng.cell(3, "y")] = 1.0
    a[:, eng.cell(4, "a")] = 0.5
    rng = np.random.default_rng(3)
    sims = np.stack([eng.solve(z=rng.standard_normal((eng.D, eng.H * eng.n)))[0].reshape(eng.D, -1)
                     for _ in range(4000)])                          # (R, D, H*n)
    emp = np.einsum("rdi,di->rd", sims, a).std(axis=0)
    assert np.abs(emp / eng.combination_sd(a) - 1).max() < 0.08


def test_spread_factor_is_an_affine_map_of_the_targets_path():
    """med + k (y - med) per step: the median stays, every other quantile moves by
    the factor, the other variables and h0 do not move, and the simulated paths and
    a linear combination carry the same map (with a scenario on)."""
    user = {(2, "a"): 1.0}
    e0, e1 = sb.Engine(_payload(D=30)), sb.Engine(_payload(D=30, spread=SPREAD))
    qs = {"lo": 0.05, "q35": 0.35, "med": 0.5, "hi": 0.95}
    (mu0, sd0, d0), (mu1, sd1, d1) = e0.moments(user), e1.moments(user)
    q0, q1 = e0.quantiles(mu0, sd0, "y", qs), e1.quantiles(mu1, sd1, "y", qs)
    k = np.array(SPREAD)
    for name in qs:
        assert np.allclose(q1[name], q0["med"] + k * (q0[name] - q0["med"]), atol=1e-8)
    assert np.allclose(d0, d1)
    for v in ("a", "b"):
        j = [e0.cell(h, v) for h in range(e0.H)]
        assert np.allclose(mu0[:, j], mu1[:, j]) and np.allclose(sd0[:, j], sd1[:, j])
    y0 = e0.cell(0, "y")
    assert np.allclose(mu1[:, y0], e1.anchor) and np.all(sd1[:, y0] == 0)
    # simulated paths: the same noise, mapped cell by cell
    z = np.random.default_rng(2).standard_normal((e0.D, e0.H * e0.n))
    Y0, Y1 = e0.solve(user, z)[0], e1.solve(user, z)[0]
    assert np.allclose(Y1[:, :, 2], q0["med"] + k * (Y0[:, :, 2] - q0["med"]), atol=1e-8)
    assert np.allclose(Y1[:, :, :2], Y0[:, :, :2])
    # a combination across steps and variables: the sd of (a k) . y
    a = np.zeros((e0.D, e0.H * e0.n))
    a[:, e0.cell(2, "y")], a[:, e0.cell(4, "y")], a[:, e0.cell(3, "b")] = 1.0, 0.7, 0.5
    assert np.allclose(e1.combination_sd(a, user), e0.combination_sd(a * e1.kvec, user))
    rng = np.random.default_rng(3)
    sims = np.stack([e1.solve(user, rng.standard_normal(z.shape))[0].reshape(e1.D, -1)
                     for _ in range(4000)])
    emp = np.einsum("rdi,di->rd", sims, a).std(axis=0)
    assert np.abs(emp / e1.combination_sd(a, user) - 1).max() < 0.08


def test_spread_must_leave_h0_alone():
    with pytest.raises(ValueError, match="1 at h0"):
        sb.Engine(_payload(D=10, spread=[0.9, 0.8, 0.8, 0.6, 0.6]))
