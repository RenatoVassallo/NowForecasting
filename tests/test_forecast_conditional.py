"""forecast.conditional: affine Waggoner-Zha conditional forecasts (synthetic, fast)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from forecast import conditional as fc


def _random_system(D=6, H=5, n=3, p=2, seed=0, time_varying=True):
    rng = np.random.default_rng(seed)
    shape_h = H if time_varying else 1
    icpt = rng.normal(size=(D, shape_h, n))
    lags = 0.3 * rng.normal(size=(D, shape_h, p, n, n)) / n
    imp = np.tril(rng.normal(size=(D, shape_h, n, n))) + 2 * np.eye(n)
    if not time_varying:
        icpt = np.broadcast_to(icpt, (D, H, n))
        lags = np.broadcast_to(lags, (D, H, p, n, n))
        imp = np.broadcast_to(imp, (D, H, n, n))
    hist = rng.normal(size=(D, p, n))
    return fc.PathSystem(icpt, lags, imp, hist)


def _loop(system, eta):
    """Naive recursion y_h = c_h + sum_j Phi_hj y_{h-j} + P_h eta_h."""
    D, H, n, p = system.n_draws, system.horizon, system.n_vars, system.n_lags
    y = np.empty((D, H, n))
    for d in range(D):
        past = [system.history[d, j] for j in range(p)]        # latest first
        for h in range(H):
            v = system.intercept[d, h].copy()
            for j in range(p):
                v += system.lags[d, h, j] @ past[j]
            v += system.impact[d, h] @ eta[d, h]
            y[d, h] = v
            past = [v] + past[:-1]
    return y


@pytest.mark.parametrize("tv", [False, True])
def test_moving_average_matches_recursion(tv):
    s = _random_system(time_varying=tv)
    rng = np.random.default_rng(1)
    eta = rng.standard_normal((s.n_draws, s.horizon, s.n_vars))
    y = fc.simulate(s, shocks=eta.reshape(s.n_draws, -1))
    np.testing.assert_allclose(y, _loop(s, eta), atol=1e-12)
    m, M = fc.moving_average(s)
    np.testing.assert_allclose(m, _loop(s, np.zeros_like(eta)), atol=1e-12)
    # block lower triangular
    n = s.n_vars
    assert np.allclose(M[:, :n, n:], 0.0)


@pytest.mark.parametrize("tv", [False, True])
def test_affine_equals_direct_solve(tv):
    s = _random_system(time_varying=tv, seed=3)
    D, H, n = s.n_draws, s.horizon, s.n_vars
    sel = fc.selection_index([(0, 0), (1, 1), (2, 1), (3, 2), (4, 1)], n)
    rng = np.random.default_rng(2)
    z = rng.standard_normal((D, H * n))
    aff = fc.affine_conditional(s, sel, z=z)
    for _ in range(5):
        c = rng.normal(size=(D, sel.size)) * 3
        y_aff = aff.evaluate(c)
        y_dir = fc.conditional_solve(s, sel, c, z)
        np.testing.assert_allclose(y_aff, y_dir, atol=1e-10)
        flat = y_aff.reshape(D, -1)
        np.testing.assert_allclose(flat[:, sel], c, atol=1e-10)   # hard conditions hold


def test_gaussian_conditional_identity_and_rotation_invariance():
    s = _random_system(time_varying=True, seed=5)
    D, H, n = s.n_draws, s.horizon, s.n_vars
    sel = fc.selection_index([(0, 0), (2, 1), (4, 2)], n)
    m, M = fc.moving_average(s)
    aff = fc.affine_conditional((m, M), sel)
    for d in range(D):
        Sig = M[d] @ M[d].T
        S = np.eye(H * n)[sel]
        K = Sig @ S.T @ np.linalg.inv(S @ Sig @ S.T)
        np.testing.assert_allclose(aff.B[d], K, atol=1e-9)
    # another square root of each step's covariance: same a and B
    rng = np.random.default_rng(9)
    Q = np.linalg.qr(rng.normal(size=(n, n)))[0]
    s2 = fc.PathSystem(s.intercept, s.lags, s.impact @ Q, s.history)
    aff2 = fc.affine_conditional(s2, sel)
    np.testing.assert_allclose(aff2.B, aff.B, atol=1e-9)
    np.testing.assert_allclose(aff2.a, aff.a, atol=1e-9)


def test_noise_covariance_is_conditional_covariance():
    s = _random_system(D=1, H=4, n=2, p=1, seed=11, time_varying=True)
    sel = fc.selection_index([(0, 0), (3, 1)], 2)
    m, M = fc.moving_average(s)
    R = 40000
    rng = np.random.default_rng(0)
    big = fc.PathSystem(*(np.repeat(a, R, axis=0) for a in
                          (s.intercept, s.lags, s.impact, s.history)))
    aff = fc.affine_conditional(big, sel, rng=rng)
    Sig = M[0] @ M[0].T
    S = np.eye(8)[sel]
    cond = Sig - Sig @ S.T @ np.linalg.inv(S @ Sig @ S.T) @ S @ Sig
    emp = np.cov(aff.e.T)
    assert np.max(np.abs(emp - cond)) < 0.05 * np.max(np.abs(cond))


def test_fold_and_rows():
    s = _random_system(seed=4)
    D, H, n = s.n_draws, s.horizon, s.n_vars
    sel = fc.selection_index([(0, 0), (1, 1), (2, 1)], n)
    z = np.random.default_rng(0).standard_normal((D, H * n))
    aff = fc.affine_conditional(s, sel, z=z)
    anchor = np.linspace(1, 2, D)
    folded = aff.fold([0], anchor[:, None])
    user = np.array([0.5, -0.5])
    full = aff.evaluate(np.column_stack([anchor, np.tile(user, (D, 1))]))
    np.testing.assert_allclose(folded.evaluate(user), full, atol=1e-12)
    rows = folded.rows([(h, 0) for h in range(H)])
    np.testing.assert_allclose(rows.evaluate(user), full[:, :, 0], atol=1e-12)


def test_crps_draws():
    from scipy import stats
    x = np.random.default_rng(0).standard_normal(200000)
    y = 0.7
    exact = y * (2 * stats.norm.cdf(y) - 1) + 2 * stats.norm.pdf(y) - 1 / np.sqrt(np.pi)
    assert abs(fc.crps_draws(x, y) - exact) < 5e-3
    small = np.array([0.3, -1.0, 2.0, 0.1])
    brute = np.mean(np.abs(small - 0.5)) - 0.5 * np.mean(np.abs(small[:, None] - small[None]))
    assert abs(fc.crps_draws(small, 0.5) - brute) < 1e-12


def _toy_frame(T=60, seed=0):
    rng = np.random.default_rng(seed)
    y = np.zeros((T, 2))
    for t in range(1, T):
        y[t] = 0.5 * y[t - 1] + rng.normal(size=2)
    idx = pd.date_range("2005-03-01", periods=T, freq="3MS")
    return pd.DataFrame(y, index=idx, columns=["a", "b"])


def test_bvar_system_matches_macropy_layout():
    MacroPy = pytest.importorskip("MacroPy")
    df = _toy_frame()
    m = MacroPy.BayesianVAR(df, lags=2, prior_type=2, post_draws=60, burnin=0.5,
                            seed=1, progress=False)
    m.sample_posterior()
    out = m.forecast(fhor=4)
    s = fc.bvar_system(m.beta_draws, m.Sigma_draws, n_vars=2, n_lags=2,
                       history=m.yy[::-1][:2], horizon=4)
    mean, M = fc.moving_average(s)
    np.testing.assert_allclose(mean, out["mean_forecasts"], atol=1e-10)
    np.testing.assert_allclose(M[:, :2, :2], np.linalg.cholesky(m.Sigma_draws), atol=1e-12)


def test_tvp_system_frozen_parameters():
    MacroPy = pytest.importorskip("MacroPy")
    if not hasattr(MacroPy, "TimeVaryingVAR"):
        pytest.skip("MacroPy without TimeVaryingVAR (needs >= 0.3.3)")
    df = _toy_frame(T=50)
    m = MacroPy.TimeVaryingVAR(df, model="TVP-SV", lags=1, post_draws=60, burnin=0.5,
                               seed=1, progress=False)
    m.sample_posterior()
    s = fc.tvp_system(m, 3, np.random.default_rng(0), drift=False)
    A, B, logvar = m._coef_at(m.T - 1)
    Ainv = np.linalg.inv(A)
    np.testing.assert_allclose(s.impact[:, 0], Ainv * np.exp(0.5 * logvar)[:, None, :],
                               atol=1e-12)
    np.testing.assert_allclose(s.lags[:, 2, 0], Ainv @ B[:, :, 1:3], atol=1e-12)
    np.testing.assert_allclose(s.intercept[:, 1], (Ainv @ B[:, :, :1])[:, :, 0], atol=1e-12)


def test_bvar_system_with_soc_dio_dummies():
    """SOC/DIO pseudo-observations change the posterior, not the coefficient layout."""
    MacroPy = pytest.importorskip("MacroPy")
    df = _toy_frame(T=70, seed=3)
    pp = {"mn_mean": 1, "lambda1": 0.2, "soc": 1.0, "dio": 1.0}
    m = MacroPy.BayesianVAR(df, lags=2, prior_type=2, prior_params=pp, post_draws=60,
                            burnin=0.5, seed=2, progress=False)
    m.select_hyperparameters(select=("lambda1", "soc", "dio"), verbose=False)
    assert m.yy_fit.shape[0] > m.yy_w.shape[0]          # dummies active
    m.sample_posterior()
    out = m.forecast(fhor=3)
    s = fc.bvar_system(m.beta_draws, m.Sigma_draws, n_vars=2, n_lags=2,
                       history=m.yy[::-1][:2], horizon=3)
    mean, _ = fc.moving_average(s)
    np.testing.assert_allclose(mean, out["mean_forecasts"], atol=1e-10)
    sel = fc.selection_index([(0, 0), (2, 1)], 2)
    z = np.random.default_rng(0).standard_normal((s.n_draws, 6))
    aff = fc.affine_conditional(s, sel, z=z)
    c = np.array([0.3, -0.2])
    np.testing.assert_allclose(aff.evaluate(c), fc.conditional_solve(s, sel, c, z), atol=1e-10)
