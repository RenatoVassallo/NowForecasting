"""UC-SV[c]-COVID: Bayesian trend-cycle model with cycle stochastic volatility and
Lenza-Primiceri pandemic scales, a faithful Python port of the authors' MATLAB
trend_cycle_toolbox (models/uc_gibbs_core.m and samplers/*), with its universal
prior rules (models/calibrate_priors.m, paper/countries/country_config.m).

Model, y_t = 100 log GDP_t (seasonally adjusted):

    y_t   = tau_t + c_t
    tau_t = tau_{t-1} + g_{t-1} + eta_t,                 eta_t  ~ N(0, q_eta_t)
    g_t   = rho_g g_{t-1} + (1 - rho_g) gbar + zeta_t,    zeta_t ~ N(0, q_zeta_t)
    c_t   = phi1 c_{t-1} + phi2 c_{t-2} + eps_t,          eps_t  ~ N(0, q_c_t)

    q_i,t = lambda_i,t exp(h_i,t)

with a random-walk log volatility on the cycle, h_c,t = h0 + omega htilde_t
(non-centred, Chan 2018), constant trend variances, and a Lenza-Primiceri scale
path lambda_i,t on all three shocks (three free factors from the first pandemic
quarter, then geometric decay). Pre-sample cycle c_0 = c_{-1} = 0; tau_1 and g_1
have Gaussian initial priors (Grant and Chan 2017).

Gibbs sweep (same order as the MATLAB engine): states (tau, g) by the precision
simulation smoother; phi (truncated to the stationarity triangle and a dominant-
root cap), gbar, rho_g, constant trend variances; cycle SV (Kim-Shephard-Chib
mixture, SVRW_gam); pandemic scales by griddy Gibbs. The precision matrix of
x = (tau, g) is assembled in the interleaved order (tau_1, g_1, tau_2, ...),
where it is banded with half-bandwidth 4, so every factorisation is O(T).

Validation (notebooks/peru/ucsv_replication, git-ignored): the integrated
likelihood reproduces the stored MATLAB log-likelihood of each cached draw, and
the Kalman filter's prediction-error decomposition agrees with it; the chain
reproduces the published Peru 1994Q1-2025Q4 posterior.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
from scipy.linalg import cholesky_banded, solve_banded
from scipy.special import ndtr, ndtri

# ------------------------------------------------------------------ prior rules
# The universal rule constants of the paper (country_config.m, identical across
# countries; frozen once on Peru).
RULES = {
    "kappa_zeta": 0.35, "eta_sd_ratio": 0.10, "lam_mult": 50.0, "lam_floor": 500.0,
    "lam_eta_ratio": 0.40, "lam_zeta_ratio": 0.02, "phi_max_modulus": 0.95,
    "trend_sv_phih": 0.90, "trend_sv_h0_var": 0.30,
}

# Kim, Shephard and Chib (1998) seven-component mixture for log chi2(1), means
# already shifted by -1.2704 (Chan's SVRW_gam).
_PJ = np.array([0.0073, .10556, .00002, .04395, .34001, .24566, .2575])
_MJ = np.array([-10.12999, -3.97281, -8.56686, 2.77786, .61942, 1.79518, -1.08819]) - 1.2704
_SIGJ = np.array([5.79596, 2.61369, 5.17950, .16735, .64009, .34023, 1.26261])


def movmean(x, w=13):
    """MATLAB toolbox movmean_local: centred mean, window shrinking at the edges."""
    x = np.asarray(x, float)
    n, half = len(x), w // 2
    c = np.concatenate([[0.0], np.cumsum(x)])
    lo = np.maximum(np.arange(n) - half, 0)
    hi = np.minimum(np.arange(n) + half, n - 1) + 1
    return (c[hi] - c[lo]) / (hi - lo)


def _ceil_1sig(x):
    f = 10.0 ** np.floor(np.log10(x))
    return np.ceil(x / f) * f


def make_priors(y, t0: int | None, rules: dict | None = RULES) -> tuple[dict, dict]:
    """Priors of make_priors.m, overridden by the rules of calibrate_priors.m.

    y: 100 log GDP of the estimation sample; t0: 0-based index of the first
    pandemic quarter (None: no pandemic in sample). Returns (priors, diagnostics).
    """
    y = np.asarray(y, float)
    T = len(y)
    dy = np.diff(y)
    g_scale = float(np.median(dy))
    cyc_scale = max(float(np.var(y - movmean(y, 13), ddof=1)), 1e-8)
    pri = {
        "phi_mean": np.array([1.5, -0.6]), "phi_prec": 16.0 * np.eye(2),
        "phi_margin": 0.01, "phi_max_modulus": 0.85,
        "gbar_mean": g_scale, "gbar_var": 0.25,
        "rho_g_mean": 0.90, "rho_g_var": 0.04, "rho_g_min": -0.95, "rho_g_max": 0.995,
        "sig2_c": (3.0, max(0.5, cyc_scale) * 2.0),
        "sig2_eta": (12.0, 0.05 ** 2 * 11.0),
        "sig2_zeta": (8.0, 0.50 ** 2 * 7.0),
        "sv_c": {"h0_mean": np.log(max(0.5, cyc_scale)), "h0_var": 10.0, "h1_var": 10.0,
                 "omega_var": 0.12, "offset": 1e-4, "phi_h": 1.0},
        "cov_c": {"lambda_min": 1.0, "lambda_max": 5000.0, "ngrid": 250, "rho_min": 0.02,
                  "rho_max": 0.98, "tau": np.inf},
        "cov_eta": {"lambda_min": 1.0, "lambda_max": 2000.0, "ngrid": 250, "rho_min": 0.02,
                    "rho_max": 0.98, "tau": 2.5},
        "cov_zeta": {"lambda_min": 1.0, "lambda_max": 100.0, "ngrid": 200, "rho_min": 0.02,
                     "rho_max": 0.98, "tau": 1.0},
        "tau0_mean": float(y[0]), "tau0_var": 9.0,
        "g0_mean": g_scale, "g0_var": 0.25,
    }
    diag = {"T": T, "g_scale": g_scale, "cyc_scale": cyc_scale}
    if rules is None:
        return pri, diag
    t_pre = T if (t0 is None or t0 + 1 < 10 or t0 >= T) else t0      # obs before t0
    ypre = y[:t_pre]
    dypre = np.diff(ypre)
    sd_glf = float(np.std(movmean(dypre, 13), ddof=1))
    cyc_pre = max(float(np.var(ypre - movmean(ypre, 13), ddof=1)), 1e-8)
    sd_zeta = rules["kappa_zeta"] * sd_glf
    sd_eta = rules["eta_sd_ratio"] * sd_zeta
    pri["sig2_zeta"] = (8.0, sd_zeta ** 2 * 7.0)
    pri["sig2_eta"] = (12.0, sd_eta ** 2 * 11.0)
    r2020 = lam = np.nan
    if t0 is not None and 1 <= t0 < T:
        med_dy = float(np.median(dypre))
        tt = np.arange(t0, min(t0 + 2, T))
        r2020 = float(np.max((y[tt] - y[tt - 1] - med_dy) ** 2) / cyc_pre)
        lam = max(rules["lam_floor"], _ceil_1sig(rules["lam_mult"] * r2020))
        pri["cov_c"]["lambda_max"] = lam
        pri["cov_eta"]["lambda_max"] = float(np.round(rules["lam_eta_ratio"] * lam))
        pri["cov_zeta"]["lambda_max"] = float(np.round(rules["lam_zeta_ratio"] * lam))
    pri["phi_max_modulus"] = rules["phi_max_modulus"]
    diag.update({"t_pre": t_pre, "sd_glf": sd_glf, "cyc_var_pre": cyc_pre,
                 "sd_zeta": sd_zeta, "sd_eta": sd_eta, "r2020": r2020, "lambda_max_c": lam})
    return pri, diag


# ------------------------------------------------------------- linear algebra
def precision_bands(y, phi, rho, gbar, qc, qe, qz, pri):
    """Lower band storage (5, 2T) of the precision K of x = (tau_1, g_1, tau_2,
    g_2, ...), the linear term b (interleaved) and the constant c0, for
    Q(x) = x'Kx - 2b'x + c0 (assemble_precision.m, 2-state form). qe[0], qz[0]
    are replaced by the initial-state prior variances."""
    T = len(y)
    p1, p2 = phi
    # centre on the first observation (the likelihood and the draw of tau - y_0
    # are invariant; it avoids cancellation between c0 and b'K^{-1}b ~ y^2/q)
    y0 = float(y[0])
    y = np.asarray(y, float) - y0
    tau0 = pri["tau0_mean"] - y0
    a = 1.0 / qc
    e = 1.0 / np.concatenate([[pri["tau0_var"]], qe[1:]])
    z = 1.0 / np.concatenate([[pri["g0_var"]], qz[1:]])
    a1 = np.append(a[1:], 0.0)          # a_{i+1}
    a2 = np.append(a[2:], [0.0, 0.0])   # a_{i+2}
    e1 = np.append(e[1:], 0.0)
    z1 = np.append(z[1:], 0.0)
    ab = np.zeros((5, 2 * T))
    ab[0, 0::2] = a + p1 * p1 * a1 + p2 * p2 * a2 + e + e1          # tau_i, tau_i
    ab[0, 1::2] = e1 + z + rho * rho * z1                            # g_i, g_i
    ab[1, 0::2] = e1                                                 # tau_i, g_i
    ab[1, 1::2] = -e1                                                # g_i, tau_{i+1}
    ab[2, 0::2] = -p1 * a1 + p1 * p2 * a2 - e1                       # tau_i, tau_{i+1}
    ab[2, 1::2] = -rho * z1                                          # g_i, g_{i+1}
    ab[4, 0::2] = -p2 * a2                                           # tau_i, tau_{i+2}
    hy = _hphi(y, p1, p2)
    w = a * hy
    btau = w - p1 * np.append(w[1:], 0.0) - p2 * np.append(w[2:], [0.0, 0.0])
    btau[0] += e[0] * tau0
    mg = np.full(T, (1.0 - rho) * gbar)
    mg[0] = pri["g0_mean"]
    wz = z * mg
    bg = wz - rho * np.append(wz[1:], 0.0)
    b = np.empty(2 * T)
    b[0::2], b[1::2] = btau, bg
    c0 = float(np.sum(a * hy * hy) + e[0] * tau0 ** 2 + np.sum(z * mg * mg))
    logdet_s = float(np.sum(np.log(qc)) - np.sum(np.log(e)) - np.sum(np.log(z)))
    return ab, b, c0, logdet_s, y0


def _hphi(x, p1, p2):
    out = np.array(x, float)
    out[1:] -= p1 * x[:-1]
    out[2:] -= p2 * x[:-2]
    return out


def _upper_from_lower(L):
    """Band storage of L' (upper, for solve_banded((0, 4), ...))."""
    u = L.shape[0] - 1
    U = np.zeros_like(L)
    for d in range(u + 1):
        U[u - d, d:] = L[d, :L.shape[1] - d]
    return U


def integrated_loglik(y, phi, rho, gbar, qc, qe, qz, pri) -> float:
    """log p(y | theta, variance paths) with (tau, g) integrated out
    (compute_loglik_kalman.m)."""
    ab, b, c0, logdet_s, _ = precision_bands(y, phi, rho, gbar, qc, qe, qz, pri)
    L = cholesky_banded(ab, lower=True)
    v = solve_banded((4, 0), L, b)
    T = len(y)
    return float(-0.5 * T * np.log(2 * np.pi) - 0.5 * (logdet_s + 2 * np.sum(np.log(L[0])))
                 + 0.5 * v @ v - 0.5 * c0)


def draw_states(y, phi, rho, gbar, qc, qe, qz, pri, rng):
    """One draw of (tau, g) from their Gaussian full conditional (sample_states.m)."""
    ab, b, _, _, y0 = precision_bands(y, phi, rho, gbar, qc, qe, qz, pri)
    L = cholesky_banded(ab, lower=True)
    U = _upper_from_lower(L)
    xhat = solve_banded((0, 4), U, solve_banded((4, 0), L, b))
    x = xhat + solve_banded((0, 4), U, rng.standard_normal(len(b)))
    return x[0::2] + y0, x[1::2]


def kalman_loglik_t(y, phi, rho, gbar, qc, qe, qz, pri):
    """Prediction-error decomposition log p(y_t | y_{1:t-1}, theta), vectorised
    over draws: phi (D, 2), rho/gbar (D,), q* (D, T). Returns (D, T)
    (kalman_filter_uc.m; same initial conditions as the precision form)."""
    phi = np.atleast_2d(phi)
    D, T = qc.shape
    Tm = np.zeros((D, 4, 4))
    Tm[:, 0, 0] = Tm[:, 0, 1] = 1.0
    Tm[:, 1, 1] = rho
    Tm[:, 2, 2], Tm[:, 2, 3] = phi[:, 0], phi[:, 1]
    Tm[:, 3, 2] = 1.0
    cv = np.zeros((D, 4))
    cv[:, 1] = (1.0 - rho) * gbar
    a = np.zeros((D, 4))
    a[:, 0], a[:, 1] = pri["tau0_mean"], pri["g0_mean"]
    P = np.zeros((D, 4, 4))
    P[:, 0, 0], P[:, 1, 1], P[:, 2, 2] = pri["tau0_var"], pri["g0_var"], qc[:, 0]
    out = np.empty((D, T))
    for t in range(T):
        if t:
            a = np.einsum("dij,dj->di", Tm, a) + cv
            P = Tm @ P @ np.transpose(Tm, (0, 2, 1))
            P[:, 0, 0] += qe[:, t]
            P[:, 1, 1] += qz[:, t]
            P[:, 2, 2] += qc[:, t]
            P = 0.5 * (P + np.transpose(P, (0, 2, 1)))
        v = y[t] - a[:, 0] - a[:, 2]
        PZ = P[:, :, 0] + P[:, :, 2]
        F = np.maximum(PZ[:, 0] + PZ[:, 2], 1e-12)
        out[:, t] = -0.5 * (np.log(2 * np.pi) + np.log(F) + v * v / F)
        K = PZ / F[:, None]
        a = a + K * v[:, None]
        P = P - K[:, :, None] * PZ[:, None, :]
        P = 0.5 * (P + np.transpose(P, (0, 2, 1)))
    return out


# --------------------------------------------------------------- the samplers
def lambda_path(T, t0, l1, l2, l3, rho):
    """covid_lambda_path.m: 1 before t0 (0-based), l1, l2, then
    1 + (l3 - 1) rho^k from t0 + 2."""
    lam = np.ones(T)
    if t0 is None or not 0 <= t0 < T:
        return lam
    lam[t0] = l1
    if t0 + 1 < T:
        lam[t0 + 1] = l2
    if t0 + 2 < T:
        lam[t0 + 2:] = 1.0 + (l3 - 1.0) * rho ** np.arange(T - t0 - 2)
    return np.maximum(lam, np.finfo(float).eps)


def _ar2_ok(p, margin, cap):
    p1, p2 = p
    bnd = 1.0 - margin
    disc = p1 * p1 + 4 * p2
    if disc < 0:
        mod = np.sqrt(-p2)
    else:
        sq = np.sqrt(disc)
        mod = max(abs((p1 + sq) / 2), abs((p1 - sq) / 2))
    return (p1 + p2 < bnd) and (p2 - p1 < bnd) and (p2 > -bnd) and (p2 < bnd) and mod <= cap


def _grid_draw(grid, logp, rng):
    p = np.exp(logp - logp.max())
    c = np.cumsum(p / p.sum())
    k = int(np.searchsorted(c, rng.random(), side="right"))
    return grid[min(k, len(grid) - 1)]


@dataclass
class Comp:
    """One shock's volatility pieces: q_t = lambda_t exp(h_t)."""
    T: int
    h0: float
    omega: float = 0.0
    htilde: np.ndarray = None
    lam: tuple = (1.0, 1.0, 1.0, 0.5)          # (lambda1, lambda2, lambda3, rho_decay)
    path: np.ndarray = None                     # lambda_t

    def __post_init__(self):
        self.htilde = np.zeros(self.T)
        self.path = np.ones(self.T)

    @property
    def h(self):
        return self.h0 + self.omega * self.htilde

    @property
    def q(self):
        return self.path * np.exp(self.h)


def sample_sv(comp: Comp, resid, pri_sv, rng):
    """SVRW_gam.m with use_first = True (the cycle): KSC mixture indicators,
    htilde by a tridiagonal precision draw, (h0, omega) jointly, random sign."""
    T = len(resid)
    r = resid / np.sqrt(comp.path)
    ys = np.log(r * r + pri_sv["offset"])
    h = comp.h
    dens = _PJ * np.exp(-0.5 * (ys[:, None] - h[:, None] - _MJ) ** 2 / _SIGJ) / np.sqrt(_SIGJ)
    cq = np.cumsum(dens / dens.sum(1, keepdims=True), axis=1)
    S = (rng.random(T)[:, None] >= cq).sum(1)              # 0-based component index
    S = np.minimum(S, 6)
    d, iom = _MJ[S], 1.0 / _SIGJ[S]
    om = comp.omega
    ph = pri_sv["phi_h"]
    s = np.ones(T)
    s[0] = (1.0 - ph * ph) if ph < 1 else 1.0 / pri_sv["h1_var"]
    s1 = np.append(s[1:], 0.0)
    kd = s + ph * ph * s1 + iom * om * om                     # diagonal
    ko = -ph * s1[:-1]                                        # super-diagonal
    ab = np.zeros((2, T))
    ab[0, 1:] = ko
    ab[1] = kd
    rhs = iom * om * (ys - d - comp.h0)
    L = cholesky_banded(ab, lower=False)                      # upper: K = U'U
    hhat = _cho_solve_up(L, rhs)
    ht = hhat + solve_banded((0, 1), L, rng.standard_normal(T))
    X = np.column_stack([np.ones(T), ht])
    iV = np.diag([1.0 / pri_sv["h0_var"], 1.0 / pri_sv["omega_var"]])
    XiO = X.T * iom
    iD = iV + XiO @ X
    bh = np.linalg.solve(iD, iV @ np.array([pri_sv["h0_mean"], 0.0]) + XiO @ (ys - d))
    C = np.linalg.cholesky(iD)
    beta = bh + np.linalg.solve(C.T, rng.standard_normal(2))
    u = 1.0 if rng.random() > 0.5 else -1.0
    comp.h0, comp.omega, comp.htilde = float(beta[0]), float(u * beta[1]), u * ht


def _cho_solve_up(U, rhs):
    """Solve (U'U) x = rhs with U upper banded (2 rows)."""
    Lt = np.zeros_like(U)                       # U' in lower storage
    Lt[0] = U[1]
    Lt[1, :-1] = U[0, 1:]
    return solve_banded((0, 1), U, solve_banded((1, 0), Lt, rhs))


def sample_covid(comp: Comp, resid, pri_cov, t0, rng):
    """sample_covid_scale_factors.m (three free factors): griddy Gibbs on each of
    lambda1, lambda2, lambda3 (log grid, optional log-normal shrinkage) and the
    decay rho (flat), given s_t = resid_t^2 / exp(h_t), t >= t0."""
    T = len(resid)
    s = (resid * resid / np.exp(comp.h))[t0:]
    n = T - t0
    lg = np.exp(np.linspace(np.log(pri_cov["lambda_min"]), np.log(pri_cov["lambda_max"]),
                            pri_cov["ngrid"]))
    rg = np.linspace(pri_cov["rho_min"], pri_cov["rho_max"], pri_cov["ngrid"])
    tau = pri_cov["tau"]
    lp_prior = 0.0 if np.isinf(tau) else -0.5 * (np.log(lg) / tau) ** 2
    l1, l2, l3, rho = comp.lam
    k = np.arange(max(n - 2, 0))

    def tail(l3v, rv):                         # (G, n-2) tail paths
        return 1.0 + (np.atleast_1d(l3v)[:, None] - 1.0) * np.atleast_1d(rv)[:, None] ** k

    def ll(lam):                               # tail log-likelihood, rows: grid points
        return -0.5 * np.sum(np.log(lam) + s[2:] / lam, axis=1)

    base = np.concatenate([[l1, l2], tail(l3, rho)[0]])[:n]
    # lambda1 and lambda2 only move one observation each
    others1 = -0.5 * np.sum(np.log(base[1:]) + s[1:] / base[1:])
    lp = -0.5 * (np.log(lg) + s[0] / lg) + others1 + lp_prior
    l1 = _grid_draw(lg, lp, rng)
    if n > 1:
        others2 = -0.5 * (np.log(l1) + s[0] / l1) - 0.5 * np.sum(np.log(base[2:]) + s[2:] / base[2:])
        lp = -0.5 * (np.log(lg) + s[1] / lg) + others2 + lp_prior
        l2 = _grid_draw(lg, lp, rng)
    else:
        l2 = _grid_draw(lg, lp_prior + 0.0 * lg, rng)
    if n > 2:
        l3 = _grid_draw(lg, ll(tail(lg, rho)) + lp_prior, rng)
        rho = _grid_draw(rg, ll(tail(np.full(len(rg), l3), rg)), rng)
    else:
        l3 = _grid_draw(lg, lp_prior + 0.0 * lg, rng)
        rho = _grid_draw(rg, 0.0 * rg, rng)
    comp.lam = (float(l1), float(l2), float(l3), float(rho))
    comp.path = lambda_path(T, t0, *comp.lam)


# ------------------------------------------------------------------ the chain
@dataclass
class Fit:
    y: np.ndarray
    t0: int | None
    priors: dict
    diag: dict
    draws: dict
    settings: dict
    seconds: float = 0.0
    criteria: dict = field(default_factory=dict)


def fit(y, t0: int | None, nloop=50000, burnin=10000, thin=10, seed=12345,
        rules: dict | None = RULES, verbose=True) -> Fit:
    """Estimate UC-SV[c]-COVID[c,lvl,g] on y (100 log GDP); t0 is the 0-based
    index of the first pandemic quarter (None: no pandemic scale)."""
    y = np.asarray(y, float)
    T = len(y)
    pri, diag = make_priors(y, t0, rules)
    rng = np.random.default_rng(seed)
    covid = t0 is not None and 0 <= t0 < T
    phi = pri["phi_mean"].copy()
    rho = min(max(pri["rho_g_mean"], pri["rho_g_min"]), pri["rho_g_max"])
    gbar = pri["gbar_mean"]
    cc = Comp(T, pri["sv_c"]["h0_mean"])
    ce = Comp(T, np.log(pri["sig2_eta"][1] / (pri["sig2_eta"][0] - 1)))
    cz = Comp(T, np.log(pri["sig2_zeta"][1] / (pri["sig2_zeta"][0] - 1)))
    nsave = (nloop - burnin) // thin
    D = {k: np.empty((nsave, T)) for k in ("trend", "drift", "cycle", "q_c", "q_eta",
                                           "q_zeta", "h_c")}
    D.update({k: np.empty(nsave) for k in ("rho_g", "gbar", "omega_c", "h0_c", "sigma2_eta",
                                           "sigma2_zeta", "loglik")})
    D["phi"] = np.empty((nsave, 2))
    for k in ("cov_c", "cov_eta", "cov_zeta"):
        D[k] = np.empty((nsave, 4))
    cap = pri["phi_max_modulus"]
    t_start = time.time()
    isave = 0
    for it in range(1, nloop + 1):
        # 1) states
        tau, g = draw_states(y, phi, rho, gbar, cc.q, ce.q, cz.q, pri, rng)
        c = y - tau
        # 2) phi | c (heteroskedastic regression, truncated)
        wc = 1.0 / cc.q
        X = np.zeros((T, 2))
        X[1, 0] = c[0]
        X[2:, 0], X[2:, 1] = c[1:-1], c[:-2]
        K = pri["phi_prec"] + (X * wc[:, None]).T @ X
        ph = np.linalg.solve(K, pri["phi_prec"] @ pri["phi_mean"] + X.T @ (wc * c))
        CK = np.linalg.cholesky(K)
        for _ in range(200):
            cand = ph + np.linalg.solve(CK.T, rng.standard_normal(2))
            if _ar2_ok(cand, pri["phi_margin"], cap):
                phi = cand
                break
        # gbar | rho, then rho | gbar
        wz = 1.0 / cz.q[1:]
        gt, gl = g[1:], g[:-1]
        aa = 1.0 - rho
        prec = 1.0 / pri["gbar_var"] + aa * aa * wz.sum()
        gbar = (pri["gbar_mean"] / pri["gbar_var"] + aa * np.sum(wz * (gt - rho * gl))) / prec \
            + rng.standard_normal() / np.sqrt(prec)
        u, v = gt - gbar, gl - gbar
        prec = 1.0 / pri["rho_g_var"] + np.sum(wz * v * v)
        mu = (pri["rho_g_mean"] / pri["rho_g_var"] + np.sum(wz * v * u)) / prec
        sd = 1.0 / np.sqrt(prec)
        p_lo, p_hi = ndtr((pri["rho_g_min"] - mu) / sd), ndtr((pri["rho_g_max"] - mu) / sd)
        rho = float(mu + sd * ndtri(p_lo + (p_hi - p_lo) * rng.random()))
        # innovations at the updated dynamics
        eta = np.empty(T)
        eta[0] = tau[0] - pri["tau0_mean"]
        eta[1:] = tau[1:] - tau[:-1] - g[:-1]
        zeta = np.empty(T)
        zeta[0] = g[0] - pri["g0_mean"]
        zeta[1:] = g[1:] - rho * g[:-1] - (1.0 - rho) * gbar
        eps = _hphi(c, phi[0], phi[1])
        # constant trend variances (inverse gamma, deflated by the pandemic scale)
        for comp, res, (nu, S) in ((ce, eta, pri["sig2_eta"]), (cz, zeta, pri["sig2_zeta"])):
            r = res[1:] / np.sqrt(comp.path[1:])
            s2 = 1.0 / rng.gamma(nu + (T - 1) / 2.0, 1.0 / (S + 0.5 * r @ r))
            comp.h0, comp.omega = float(np.log(s2)), 0.0
        # 3) cycle SV
        sample_sv(cc, eps, pri["sv_c"], rng)
        # 4) pandemic scales
        if covid:
            sample_covid(cc, eps, pri["cov_c"], t0, rng)
            sample_covid(ce, eta, pri["cov_eta"], t0, rng)
            sample_covid(cz, zeta, pri["cov_zeta"], t0, rng)
        if it > burnin and (it - burnin) % thin == 0:
            D["trend"][isave], D["drift"][isave], D["cycle"][isave] = tau, g, c
            D["q_c"][isave], D["q_eta"][isave], D["q_zeta"][isave] = cc.q, ce.q, cz.q
            D["h_c"][isave] = cc.h
            D["phi"][isave], D["rho_g"][isave], D["gbar"][isave] = phi, rho, gbar
            D["omega_c"][isave], D["h0_c"][isave] = abs(cc.omega), cc.h0
            D["sigma2_eta"][isave], D["sigma2_zeta"][isave] = np.exp(ce.h0), np.exp(cz.h0)
            D["cov_c"][isave], D["cov_eta"][isave], D["cov_zeta"][isave] = cc.lam, ce.lam, cz.lam
            D["loglik"][isave] = integrated_loglik(y, phi, rho, gbar, cc.q, ce.q, cz.q, pri)
            isave += 1
        if verbose and it % 10000 == 0:
            print(f"   {it} / {nloop}  ({time.time() - t_start:.0f}s)", flush=True)
    settings = {"nloop": nloop, "burnin": burnin, "thin": thin, "seed": seed}
    return Fit(y, t0, pri, diag, D, settings, time.time() - t_start)


# ------------------------------------------------------- beyond the sample
def extended_variances(f: Fit, idx, H: int, rng):
    """Variance paths of draws ``idx`` over T+H quarters: in sample the stored
    q paths; beyond, the pandemic scale paths continue their geometric tail, the
    cycle log volatility its random walk from h_T (increments omega nu, nu ~
    N(0, 1)) and the trend variances stay at their constant levels."""
    D, T = f.draws, len(f.y)
    idx = np.asarray(idx)
    n = idx.size
    out = []
    for key, cov in (("q_c", "cov_c"), ("q_eta", "cov_eta"), ("q_zeta", "cov_zeta")):
        lam = np.stack([lambda_path(T + H, f.t0, *D[cov][i]) for i in idx])
        if key == "q_c":
            walk = D["omega_c"][idx, None] * np.cumsum(rng.standard_normal((n, H)), axis=1)
            base = np.exp(D["h_c"][idx, -1:] + walk)
        else:
            base = np.repeat((D["sigma2_eta"] if key == "q_eta" else D["sigma2_zeta"])[idx, None],
                             H, axis=1)
        out.append(np.concatenate([D[key][idx], lam[:, T:] * base], axis=1))
    return out


def states_given(f: Fit, Y, idx, rng):
    """For each draw i in ``idx``, one draw of (tau, g) from the exact conditional
    given the row of Y (n, T+H): the sample extended with one path of future
    observations (the nowcast and the forecast), the parameters of draw i and its
    extended variance paths."""
    D = f.draws
    Y = np.atleast_2d(Y)
    qc, qe, qz = extended_variances(f, idx, Y.shape[1] - len(f.y), rng)
    tau, g = np.empty(Y.shape), np.empty(Y.shape)
    for r, i in enumerate(np.asarray(idx)):
        tau[r], g[r] = draw_states(Y[r], D["phi"][i], D["rho_g"][i], D["gbar"][i],
                                   qc[r], qe[r], qz[r], f.priors, rng)
    return tau, g


# ----------------------------------------------------------------- criteria
def criteria(f: Fit) -> dict:
    """DIC (plug-in at posterior means of dynamics and variance paths) and WAIC
    from one-step-ahead predictive densities (compute_log_marginal_likelihood.m)."""
    D, y, pri = f.draws, f.y, f.priors
    dbar = -2.0 * D["loglik"].mean()
    dhat = -2.0 * integrated_loglik(y, D["phi"].mean(0), D["rho_g"].mean(), D["gbar"].mean(),
                                    D["q_c"].mean(0), D["q_eta"].mean(0), D["q_zeta"].mean(0), pri)
    LL = np.concatenate([
        kalman_loglik_t(y, D["phi"][i:i + 500], D["rho_g"][i:i + 500], D["gbar"][i:i + 500],
                        D["q_c"][i:i + 500], D["q_eta"][i:i + 500], D["q_zeta"][i:i + 500], pri)
        for i in range(0, len(D["loglik"]), 500)])
    mx = LL.max(0)
    lppd = float(np.sum(np.log(np.mean(np.exp(LL - mx), 0)) + mx))
    pwaic = float(np.sum(LL.var(0, ddof=1)))
    pd_ = dbar - dhat
    return {"pD": pd_, "DIC": dhat + 2 * pd_, "WAIC": -2 * (lppd - pwaic), "pWAIC": pwaic,
            "lppd": lppd}


def root_modulus(phi):
    """Dominant AR(2) root modulus per draw."""
    p1, p2 = phi[:, 0], phi[:, 1]
    disc = p1 * p1 + 4 * p2
    sq = np.sqrt(np.abs(disc))
    real = np.maximum(np.abs((p1 + sq) / 2), np.abs((p1 - sq) / 2))
    return np.where(disc < 0, np.sqrt(np.abs(p2)), real)


def param_table(f: Fit) -> dict:
    """The paper's parameter cells: (median, sd with ddof 0)."""
    D = f.draws
    cells = {"phi1": D["phi"][:, 0], "phi2": D["phi"][:, 1], "root": root_modulus(D["phi"]),
             "rho_g": D["rho_g"], "gbar_ann": 4 * D["gbar"], "sigma_c": np.exp(D["h0_c"] / 2),
             "omega_c": D["omega_c"], "lambda_c1": D["cov_c"][:, 0],
             "lambda_c2": D["cov_c"][:, 1], "lambda_c3": D["cov_c"][:, 2],
             "rho_c": D["cov_c"][:, 3]}
    return {k: (float(np.median(v)), float(np.std(v))) for k, v in cells.items()}


__all__ = ["RULES", "make_priors", "fit", "criteria", "param_table", "integrated_loglik",
           "extended_variances", "states_given",
           "kalman_loglik_t", "draw_states", "lambda_path", "root_modulus", "Fit"]
