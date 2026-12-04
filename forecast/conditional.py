"""Waggoner-Zha conditional forecasts as an affine map of the condition values.

The browser product needs scenario fans without a Python kernel. The property
that makes this possible: for ONE posterior draw (and, for a time-varying
model, ONE simulated future path of its coefficients and log-volatilities) the
stacked forecast path is Gaussian and linear in the structural shocks,

    Y_d = m_d + M_d eta,        eta ~ N(0, I_{nH}),

where ``m_d`` is the no-shock path and ``M_d`` (block lower triangular) maps
the shocks of every step to every later step. A set of hard conditions
``S Y = c`` (``S`` selects q cells of the path) restricts the shocks to
``R eta = r(c)`` with ``R = S M_d`` and ``r(c) = c - S m_d``. Waggoner and Zha
(1999) draw ``eta = R^+ r(c) + (I - R^+ R) z`` with ``z ~ N(0, I)``, so

    Y_d(c) = a_d + B_d c + e_d,
    a_d = m_d - M_d R^+ S m_d,   B_d = M_d R^+,   e_d = M_d (I - R^+ R) z_d.

``a_d`` and ``B_d`` do not depend on ``c`` and the noise ``e_d`` is independent
of it: a browser holding ``{a_d + e_d, B_d}`` reproduces the conditional fan
for ANY condition path with one matrix product per draw. When ``R`` has full
row rank, ``M R^+ = Sigma S' (S Sigma S')^{-1}`` with ``Sigma = M M'``: the
draw is the exact Gaussian conditional of the path, so the result does not
depend on the identification used to build ``M`` (any square root of the
reduced-form covariance gives the same distribution).

Scope and caveats, stated once:

- Conditioning acts on the shocks, draw by draw. The posterior of the
  parameters (and, for TVP-SV, of the future parameter and volatility path)
  is NOT reweighted by the likelihood of the imposed path. This is the
  standard practice (Canova-Ferroni BVAR_ toolbox, MacroPy) and the reason the
  map stays affine.
- The selection ``S`` (which cells are conditioned) is fixed. A different set
  of conditioned cells is a different ``{a, B, e}``.

One implementation covers both model families through :class:`PathSystem`:
per draw and per forecast step, an intercept, the lag matrices and an impact
matrix. A constant-parameter BVAR repeats them over the steps
(:func:`bvar_system`); a TVP-SV model carries the drifting coefficients and
log-volatilities simulated forward per draw (:func:`tvp_system`).

No data loading here; the lab drivers and the pipeline own the data.

References
==========
Waggoner, D.F. & Zha, T. (1999). Conditional forecasts in dynamic multivariate
models. Review of Economics and Statistics 81(4), 639-651.
Chan, J.C.C. & Eisenstat, E. (2018). Bayesian model comparison for
time-varying parameter VARs with stochastic volatility. JAE 33(4), 509-532.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import numpy as np

__all__ = [
    "PathSystem",
    "AffineConditional",
    "OutputRows",
    "bvar_system",
    "tvp_system",
    "moving_average",
    "simulate",
    "selection_index",
    "affine_conditional",
    "conditional_solve",
    "crps_draws",
    "log_score_draws",
]


# =========================================================================== #
# The per-draw, per-step system
# =========================================================================== #
@dataclass(frozen=True)
class PathSystem:
    """Reduced-form VAR over a forecast window, draw by draw and step by step.

    For draw ``d`` and step ``h = 0..H-1`` (step 0 is the first period after
    the last observation)::

        y_h = intercept[d, h] + sum_{j=1..p} lags[d, h, j-1] y_{h-j}
              + impact[d, h] eta_h,          eta_h ~ N(0, I_n),

    with ``y_{-j}`` read from ``history[d, j-1]`` (``history[d, 0]`` is the
    last observation). Arrays may be broadcast views (constant parameters).

    Attributes
    ==========
    intercept : (D, H, n)
    lags : (D, H, p, n, n)
    impact : (D, H, n, n)
        Any square root of the step's reduced-form innovation covariance.
    history : (D, p, n)
    """

    intercept: np.ndarray
    lags: np.ndarray
    impact: np.ndarray
    history: np.ndarray

    def __post_init__(self):
        D, H, n = self.intercept.shape
        p = self.lags.shape[2]
        if self.lags.shape != (D, H, p, n, n):
            raise ValueError(f"lags must be (D, H, p, n, n) = {(D, H, p, n, n)}; "
                             f"got {self.lags.shape}")
        if self.impact.shape != (D, H, n, n):
            raise ValueError(f"impact must be (D, H, n, n); got {self.impact.shape}")
        if self.history.shape != (D, p, n):
            raise ValueError(f"history must be (D, p, n) = {(D, p, n)}; "
                             f"got {self.history.shape}")

    @property
    def n_draws(self) -> int:
        return self.intercept.shape[0]

    @property
    def horizon(self) -> int:
        return self.intercept.shape[1]

    @property
    def n_vars(self) -> int:
        return self.intercept.shape[2]

    @property
    def n_lags(self) -> int:
        return self.lags.shape[2]


def _as_history(history: np.ndarray, D: int, p: int, n: int) -> np.ndarray:
    """(p, n) or (D, p, n) history, latest observation first."""
    h = np.asarray(history, dtype=float)
    if h.ndim == 2:
        if h.shape != (p, n):
            raise ValueError(f"history must be (p, n) = {(p, n)}; got {h.shape}")
        return np.broadcast_to(h, (D, p, n))
    if h.shape != (D, p, n):
        raise ValueError(f"history must be (D, p, n) = {(D, p, n)}; got {h.shape}")
    return h


def bvar_system(beta_draws: np.ndarray, sigma_draws: np.ndarray, *, n_vars: int,
                n_lags: int, history: np.ndarray, horizon: int,
                constant: bool = True) -> PathSystem:
    """Constant-parameter :class:`PathSystem` from MacroPy ``BayesianVAR`` draws.

    Parameters
    ==========
    beta_draws : (D, k n)
        Vectorised coefficients in MacroPy's layout: per equation (Fortran
        order) the rows ``[lag-1 vars, ..., lag-p vars, constant]``.
    sigma_draws : (D, n, n)
        Reduced-form covariance draws; the impact is their Cholesky factor.
    history : (p, n) or (D, p, n)
        The last ``p`` observations, latest first.
    constant : bool
        Whether the coefficient vector carries a constant (no other
        deterministic or exogenous regressors are supported).
    """
    beta = np.asarray(beta_draws, dtype=float)
    sig = np.asarray(sigma_draws, dtype=float)
    n, p = int(n_vars), int(n_lags)
    k = n * p + int(constant)
    D = beta.shape[0]
    if beta.shape[1] != k * n:
        raise ValueError(f"beta_draws has {beta.shape[1]} coefficients; expected "
                         f"{k * n} (n={n}, p={p}, constant={constant}). Exogenous "
                         "regressors other than the constant are not supported.")
    B = beta.reshape(D, n, k).transpose(0, 2, 1)        # (D, k, n), Fortran per draw
    lagm = np.stack([B[:, j * n:(j + 1) * n, :].transpose(0, 2, 1) for j in range(p)],
                    axis=1)                               # (D, p, n, n): y = Phi_j y_{-j}
    icpt = B[:, n * p, :] if constant else np.zeros((D, n))
    impact = np.linalg.cholesky(sig)
    H = int(horizon)
    return PathSystem(
        intercept=np.broadcast_to(icpt[:, None, :], (D, H, n)),
        lags=np.broadcast_to(lagm[:, None], (D, H, p, n, n)),
        impact=np.broadcast_to(impact[:, None], (D, H, n, n)),
        history=_as_history(history, D, p, n),
    )


def tvp_system(model, horizon: int, rng: np.random.Generator, *, drift: bool = True,
               reps: int = 1, history: np.ndarray | None = None) -> PathSystem:
    """:class:`PathSystem` from a fitted MacroPy ``TimeVaryingVAR`` (>= 0.3.3).

    Mirrors ``TimeVaryingVAR.forecast``: from the last in-sample states of each
    stored draw, the drifting coefficients and the log-volatilities follow
    their random walks over the horizon (``drift=True``, the model's
    predictive density) or stay frozen (``drift=False``). Each simulated
    parameter path defines one draw's reduced form step by step::

        intercept_h = A_h^{-1} mu_h,   Phi_{h,j} = A_h^{-1} B_{h,j},
        impact_h = A_h^{-1} diag(exp(h_h / 2)).

    The parameter paths are drawn here with ``rng`` (no reliance on MacroPy's
    own generator), so the forecast-shock draws stay separate.

    Parameters
    ==========
    model : MacroPy.TimeVaryingVAR
        With ``sample_posterior()`` already run.
    reps : int
        Parameter paths per stored draw.
    history : (p, n), optional
        Override of the last ``p`` observations (latest first); default the
        model's own sample end.
    """
    if model.draws is None:
        raise RuntimeError("Call sample_posterior() on the TimeVaryingVAR first.")
    n, p, H = model.n_endo, model.lags, int(horizon)
    dr = model.draws
    save = dr["save_idx"]
    ns = save.shape[0] * int(reps)

    def rep(a):
        return np.repeat(a, reps, axis=0)

    kf, kb = model.kf, model.kb
    coef = np.zeros((ns, kf))
    if model.kc:
        coef[:, model.const_idx] = rep(dr["const"][save])
    if model.ks:
        states = rep(dr["states"][:, -1, :]).copy()
        state_sd = np.sqrt(rep(dr["state_var"][save]))
    if model.sv:
        logvar = rep(dr["h"][:, -1, :]).copy()
        vol_sd = np.sqrt(rep(dr["vol_var"][save]))
    else:
        logvar = np.log(rep(dr["sig2"][save]))

    icpt = np.empty((ns, H, n))
    lagm = np.empty((ns, H, p, n, n))
    impact = np.empty((ns, H, n, n))
    eye = np.eye(n)
    for h in range(H):
        if model.ks:
            if drift:
                states = states + state_sd * rng.standard_normal(states.shape)
            coef[:, model.state_idx] = states
        if model.sv and drift:
            logvar = logvar + vol_sd * rng.standard_normal(logvar.shape)
        Bst = coef[:, :kb].reshape(ns, n, 1 + n * p)
        A = np.broadcast_to(eye, (ns, n, n)).copy()
        A[:, model._a_rows, model._a_cols] = coef[:, kb:]
        Ainv = np.linalg.inv(A)
        red = Ainv @ Bst                                   # (ns, n, 1 + n p)
        icpt[:, h] = red[:, :, 0]
        for j in range(p):
            lagm[:, h, j] = red[:, :, 1 + j * n:1 + (j + 1) * n]
        impact[:, h] = Ainv * np.exp(0.5 * logvar)[:, None, :]
    hist = model.yy[::-1][:p] if history is None else np.asarray(history, dtype=float)
    return PathSystem(icpt, lagm, impact, _as_history(hist, ns, p, n))


# =========================================================================== #
# Moving-average representation of the stacked path
# =========================================================================== #
def moving_average(system: PathSystem) -> tuple[np.ndarray, np.ndarray]:
    """No-shock path ``m`` (D, H, n) and shock map ``M`` (D, H n, H n).

    ``Y = m + M eta`` with ``Y`` and ``eta`` stacked step-major (cell
    ``(h, i)`` at position ``h n + i``). ``M`` is block lower triangular:
    block ``(h, k)`` is the response at step ``h`` to the standardized shock of
    step ``k``, through the step-specific lag matrices (time-varying
    coefficients included).
    """
    D, H, n, p = system.n_draws, system.horizon, system.n_vars, system.n_lags
    m = np.empty((D, H, n))
    for h in range(H):
        acc = np.array(system.intercept[:, h], dtype=float)
        for j in range(1, p + 1):
            prev = m[:, h - j] if h - j >= 0 else system.history[:, j - h - 1]
            acc = acc + np.einsum("dab,db->da", system.lags[:, h, j - 1], prev)
        m[:, h] = acc

    M = np.zeros((D, H * n, H * n))
    for k in range(H):
        psi = {k: np.array(system.impact[:, k], dtype=float)}
        M[:, k * n:(k + 1) * n, k * n:(k + 1) * n] = psi[k]
        for h in range(k + 1, H):
            acc = np.zeros((D, n, n))
            for j in range(1, min(p, h - k) + 1):
                acc += system.lags[:, h, j - 1] @ psi[h - j]
            psi[h] = acc
            M[:, h * n:(h + 1) * n, k * n:(k + 1) * n] = acc
    return m, M


def simulate(system: PathSystem, rng: np.random.Generator | None = None, *,
             shocks: np.ndarray | None = None) -> np.ndarray:
    """Unconditional predictive paths (D, H, n): ``m + M eta`` per draw."""
    m, M = moving_average(system)
    D, H, n = m.shape
    if shocks is None:
        if rng is None:
            raise ValueError("pass rng or shocks")
        shocks = rng.standard_normal((D, H * n))
    y = m.reshape(D, H * n) + np.einsum("dij,dj->di", M, shocks.reshape(D, H * n))
    return y.reshape(D, H, n)


def selection_index(cells: Iterable[tuple[int, int]], n_vars: int) -> np.ndarray:
    """Flat positions of conditioned cells ``(step, variable)`` (step-major)."""
    idx = np.array([int(h) * int(n_vars) + int(i) for h, i in cells], dtype=int)
    if idx.size != np.unique(idx).size:
        raise ValueError("duplicate conditioned cells")
    return idx


# =========================================================================== #
# The affine representation
# =========================================================================== #
@dataclass
class AffineConditional:
    """Conditional draws ``Y_d(c) = a_d + B_d c_d + e_d`` for a fixed selection.

    Attributes
    ==========
    a : (D, H n)      condition-free part
    B : (D, H n, q)   loading on the q condition values (order of ``selection``)
    e : (D, H n)      Waggoner-Zha null-space noise, independent of ``c``
    selection : (q,)  flat positions of the conditioned cells
    n_vars : int
    """

    a: np.ndarray
    B: np.ndarray
    e: np.ndarray
    selection: np.ndarray
    n_vars: int

    @property
    def horizon(self) -> int:
        return self.a.shape[1] // self.n_vars

    def evaluate(self, values: np.ndarray, *, noise: bool = True) -> np.ndarray:
        """Paths (D, H, n) for condition values ``(q,)`` or per draw ``(D, q)``."""
        c = np.asarray(values, dtype=float)
        D = self.a.shape[0]
        if c.ndim == 1:
            c = np.broadcast_to(c, (D, c.size))
        if c.shape != (D, self.selection.size):
            raise ValueError(f"values must be (q,) or (D, q) with q={self.selection.size}")
        y = self.a + np.einsum("diq,dq->di", self.B, c)
        if noise:
            y = y + self.e
        return y.reshape(D, self.horizon, self.n_vars)

    def fold(self, positions: Sequence[int], values: np.ndarray) -> "AffineConditional":
        """Fix some conditions (e.g. a per-draw anchor) into ``a``.

        ``positions`` index into ``selection``; ``values`` is ``(k,)`` or
        ``(D, k)``. The returned map keeps the remaining conditions as inputs.
        """
        pos = np.asarray(positions, dtype=int)
        v = np.asarray(values, dtype=float)
        D = self.a.shape[0]
        if v.ndim == 1:
            v = np.broadcast_to(v, (D, pos.size))
        keep = np.setdiff1d(np.arange(self.selection.size), pos)
        a = self.a + np.einsum("diq,dq->di", self.B[:, :, pos], v)
        return AffineConditional(a=a, B=self.B[:, :, keep].copy(), e=self.e,
                                 selection=self.selection[keep], n_vars=self.n_vars)

    def rows(self, cells: Iterable[tuple[int, int]]) -> "OutputRows":
        """Restrict the OUTPUT to some cells (e.g. GDP at every step) for export."""
        return OutputRows(self, selection_index(cells, self.n_vars))


class OutputRows:
    """Output-restricted view of an :class:`AffineConditional` (export helper).

    ``a``, ``B``, ``e`` keep only the chosen output cells (in the given order);
    ``evaluate`` returns (D, n_cells). For a browser export, ``a + e`` and
    ``B`` suffice, because the noise does not depend on the conditions.
    """

    def __init__(self, parent: AffineConditional, idx: np.ndarray):
        self.a = parent.a[:, idx]
        self.B = parent.B[:, idx, :]
        self.e = parent.e[:, idx]
        self.selection = parent.selection
        self.cells = idx

    def evaluate(self, values: np.ndarray, *, noise: bool = True) -> np.ndarray:
        c = np.asarray(values, dtype=float)
        D = self.a.shape[0]
        if c.ndim == 1:
            c = np.broadcast_to(c, (D, c.size))
        y = self.a + np.einsum("diq,dq->di", self.B, c)
        return y + self.e if noise else y


def affine_conditional(system_or_ma, selection: np.ndarray, *,
                       rng: np.random.Generator | None = None,
                       z: np.ndarray | None = None,
                       rcond: float = 1e-10) -> AffineConditional:
    """Waggoner-Zha conditional forecast as ``a + B c + e`` for every draw.

    Parameters
    ==========
    system_or_ma : PathSystem or (m, M)
        The system, or its :func:`moving_average`.
    selection : (q,)
        Flat positions of the conditioned cells (:func:`selection_index`).
    rng, z :
        Source of the null-space noise: ``z`` (D, H n) standard normals, or a
        generator to draw them. With neither, ``e`` is zero (conditional mean
        of each draw: parameter uncertainty only).
    rcond : float
        Relative singular-value cutoff of the pseudo-inverse.
    """
    m, M = moving_average(system_or_ma) if isinstance(system_or_ma, PathSystem) \
        else system_or_ma
    D, H, n = m.shape
    sel = np.asarray(selection, dtype=int)
    mf = m.reshape(D, H * n)
    if sel.size == 0:
        a = mf.copy()
        B = np.zeros((D, H * n, 0))
        zz = _noise(D, H * n, rng, z)
        e = np.einsum("dij,dj->di", M, zz)
        return AffineConditional(a, B, e, sel, n)
    R = M[:, sel, :]                                       # (D, q, Hn)
    Rp = np.linalg.pinv(R, rcond=rcond)                    # (D, Hn, q)
    B = M @ Rp                                             # (D, Hn, q)
    a = mf - np.einsum("diq,dq->di", B, mf[:, sel])
    zz = _noise(D, H * n, rng, z)
    proj = zz - np.einsum("diq,dq->di", Rp, np.einsum("dqj,dj->dq", R, zz))
    e = np.einsum("dij,dj->di", M, proj)
    return AffineConditional(a, B, e, sel, n)


def _noise(D, k, rng, z):
    if z is not None:
        z = np.asarray(z, dtype=float)
        if z.shape != (D, k):
            raise ValueError(f"z must be (D, H n) = {(D, k)}")
        return z
    if rng is not None:
        return rng.standard_normal((D, k))
    return np.zeros((D, k))


def conditional_solve(system_or_ma, selection: np.ndarray, values: np.ndarray,
                      z: np.ndarray, *, rcond: float = 1e-10) -> np.ndarray:
    """Direct per-draw Waggoner-Zha solve (validation reference for the affine map).

    For each draw: SVD of ``R = S M``, minimum-norm shocks ``V1 D^-1 U1' r``
    plus the null-space projection ``V2 V2' z`` of the same ``z``; then
    ``Y = m + M eta``. Loops over draws and never forms ``R^+`` explicitly.
    Returns paths (D, H, n).
    """
    m, M = moving_average(system_or_ma) if isinstance(system_or_ma, PathSystem) \
        else system_or_ma
    D, H, n = m.shape
    sel = np.asarray(selection, dtype=int)
    c = np.asarray(values, dtype=float)
    if c.ndim == 1:
        c = np.broadcast_to(c, (D, sel.size))
    mf = m.reshape(D, H * n)
    out = np.empty((D, H * n))
    for d in range(D):
        R = M[d][sel]
        r = c[d] - mf[d, sel]
        U, s, Vt = np.linalg.svd(R, full_matrices=True)
        rank = int(np.sum(s > rcond * s[0])) if s.size else 0
        V = Vt.T
        eta = V[:, :rank] @ ((U[:, :rank].T @ r) / s[:rank])
        V2 = V[:, rank:]
        eta = eta + V2 @ (V2.T @ z[d])
        out[d] = mf[d] + M[d] @ eta
    return out.reshape(D, H, n)


# =========================================================================== #
# Scores from draws
# =========================================================================== #
def crps_draws(draws: np.ndarray, y: float | np.ndarray) -> np.ndarray:
    """Sample CRPS ``E|X - y| - E|X - X'| / 2`` along the last axis.

    ``draws`` (..., m); ``y`` broadcastable to ``draws.shape[:-1]``. Uses the
    sorted-sample identity ``sum_ij |x_i - x_j| = 2 sum_i (2i - m - 1) x_(i)``
    (O(m log m)).
    """
    x = np.sort(np.asarray(draws, dtype=float), axis=-1)
    m = x.shape[-1]
    yv = np.asarray(y, dtype=float)[..., None]
    t1 = np.mean(np.abs(x - yv), axis=-1)
    w = 2.0 * np.arange(1, m + 1) - m - 1
    t2 = np.sum(w * x, axis=-1) / (m * m)
    return t1 - t2


def log_score_draws(draws: np.ndarray, y: float) -> float:
    """Log predictive density at ``y`` from a Gaussian KDE (Silverman bandwidth)."""
    x = np.asarray(draws, dtype=float).ravel()
    sd = np.std(x, ddof=1)
    iqr = np.subtract(*np.percentile(x, [75, 25]))
    bw = 0.9 * min(sd, iqr / 1.34 if iqr > 0 else sd) * x.size ** (-0.2)
    if not np.isfinite(bw) or bw <= 0:
        return float("nan")
    u = (float(y) - x) / bw
    dens = np.mean(np.exp(-0.5 * u * u)) / (bw * np.sqrt(2.0 * np.pi))
    return float(np.log(max(dens, 1e-300)))
