"""Scenario engine for the browser: exact Gaussian conditioning, draw by draw.

For one posterior draw of a constant-parameter VAR the stacked forecast path is

    Y = m + M eta,      eta ~ N(0, I),      M block lower Toeplitz,
    M[(h, k)] = Theta_{h-k}   (impulse responses to the standardized shocks),

so under hard conditions ``Y_C = c`` (any cells, any number) the path is
Gaussian, exactly, with ``Sigma = M M'``:

    mean = m + Sigma[:, C] K^{-1} (c - m_C),    K = Sigma[C, C],
    var  = diag(Sigma) - diag(Sigma[:, C] K^{-1} Sigma[C, :]).

The predictive under a scenario is the equal-weight mixture of these Gaussians
over the posterior draws, and its quantiles are computed exactly (no simulated
shocks): a Rao-Blackwellised fan. Against simulating one path per draw this
removes the shock noise entirely; on the Peru BVAR (five independent chains)
1000 Rao-Blackwellised draws of a long thinned chain vary half as much as 5000
simulated ones. The mean is the Waggoner-Zha (1999) conditional forecast
(``forecast.conditional.conditional_solve`` with zero noise); :meth:`Engine.solve`
keeps the simulated version as the test reference.

What the browser receives, per draw: the no-shock path ``m`` (H*n) and the H
blocks ``Theta`` (n x n each), rounded, plus the target's h0 anchor and any
other h0 cell pinned per draw (``anchor_cells``: an unpublished China quarter
at its satellite nowcast density). Everything
the site publishes (the unconditional fan, the scenario presets) is computed
HERE from the rounded arrays with :class:`Engine`, the reference implementation
of ``publish/web/scenario_engine.js``, so the page reproduces it.

Severity of a scenario: the Mahalanobis distance of the user's cells from the
model's expectation given the observed conditions, ``d2 = r' K^{-1} r`` over all
conditions minus the same over the h0 conditions alone, per draw. Under the
model d2 is chi-square with q degrees of freedom, but that is the wrong
yardstick for a chosen path: a smooth path sits much closer to the centre than a
typical (wiggly) draw, so chi2(q) calls a 2 sd stress on all three variables
"p = 0.37". The page reports instead ``z = sqrt(median d2)`` in sd and
``Phi(-z)``, the model's probability of an outcome at least that far out along
the scenario's own direction ``K^{-1} r`` (exact for each Gaussian draw).

Spread factor (payload ``spread``, one number per step, 1 at h0): the target's
path is published as ``y' = med + k (y - med)`` per step, ``med`` the predictive
median of that step under the conditions in force (``forecast.var_fan``: the
factor comes from the model's own past forecasts). Per draw the conditional
Gaussian keeps its shape: mean ``med + k (mu - med)``, sd ``k sd``; the median
does not move. A linear combination ``a . y'`` has the sd of ``(a k) . y``.
"""

from __future__ import annotations

import math

import numpy as np

VERSION = 4
DECIMALS = 3
PRESET_Q = {"q02": 0.02275, "q16": 0.15866, "median": 0.5, "q84": 0.84134, "q98": 0.97725}


# --------------------------------------------------------------------------- #
# the normal distribution, identical in the JavaScript twin
# --------------------------------------------------------------------------- #
def ncdf(x):
    """Standard normal CDF, Hart (1968) double-precision algorithm (West 2005);
    absolute error below 1e-15. The JavaScript engine uses the same formula."""
    x = np.asarray(x, dtype=float)
    a = np.abs(x)
    e = np.exp(-0.5 * a * a)
    num = ((((((3.52624965998911e-02 * a + 0.700383064443688) * a + 6.37396220353165) * a
              + 33.912866078383) * a + 112.079291497871) * a + 221.213596169931) * a
           + 220.206867912376)
    den = (((((((8.83883476483184e-02 * a + 1.75566716318264) * a + 16.064177579207) * a
               + 86.7807322029461) * a + 296.564248779674) * a + 637.333633378831) * a
            + 793.826512519948) * a + 440.413735824752)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        b = a + 0.65
        for k in (4.0, 3.0, 2.0, 1.0):
            b = a + k / b
        tail = np.where(a < 7.07106781186547, e * num / den, e / b / 2.506628274631)
    tail = np.where(a > 37.0, 0.0, tail)
    return np.where(x > 0, 1.0 - tail, tail)


def mix_quantile(mu: np.ndarray, sd: np.ndarray, p: float) -> float:
    """The p-quantile of the equal-weight mixture of N(mu_d, sd_d^2).

    Safeguarded Newton on the mixture CDF (bisection when a step leaves the
    bracket), started from the moment-matched normal. A column with no spread
    (a conditioned cell, or the anchored h0) is a set of point masses: its
    quantile is numpy's linear empirical one, as before.
    """
    mu, sd = np.asarray(mu, dtype=float), np.asarray(sd, dtype=float)
    if sd.max() < 1e-9:
        return float(np.quantile(mu, p))
    pos = sd > 0
    s_ = np.where(pos, sd, 1.0)
    mean = mu.mean()
    s = math.sqrt(max(float(np.mean(sd * sd + mu * mu)) - mean * mean, 1e-300))
    lo, hi = float((mu - 10 * sd).min()), float((mu + 10 * sd).max())
    x = min(max(mean + s * 4.91 * (p ** 0.14 - (1 - p) ** 0.14), lo), hi)
    for _ in range(100):
        u = (x - mu) / s_
        F = float(np.mean(np.where(pos, ncdf(u), (x >= mu) * 1.0)))
        f = float(np.mean(np.where(pos, np.exp(-0.5 * u * u) / (2.5066282746310002 * s_), 0.0)))
        if F < p:
            lo = x
        else:
            hi = x
        if abs(F - p) < 1e-12 or hi - lo < 1e-10:
            break
        xn = x - (F - p) / f if f > 0 else lo - 1.0
        x = xn if lo < xn < hi else 0.5 * (lo + hi)
    return float(x)


# --------------------------------------------------------------------------- #
# export
# --------------------------------------------------------------------------- #
def theta_blocks(M: np.ndarray, H: int, n: int, tol: float = 1e-9) -> np.ndarray:
    """(D, H, n, n) impulse blocks of a block lower-Toeplitz ``M`` (checked)."""
    theta = np.stack([M[:, h * n:(h + 1) * n, 0:n] for h in range(H)], axis=1)
    err = np.abs(build_M(theta) - M).max()
    if err > tol:
        raise ValueError(f"M is not block Toeplitz (max error {err:.2e}): time-varying "
                         "parameters need the full M")
    return theta


def build_M(theta: np.ndarray) -> np.ndarray:
    D, H, n, _ = theta.shape
    M = np.zeros((D, H * n, H * n))
    for h in range(H):
        for k in range(h + 1):
            M[:, h * n:(h + 1) * n, k * n:(k + 1) * n] = theta[:, h - k]
    return M


def payload(m: np.ndarray, M: np.ndarray, anchor: np.ndarray, *, order: list[str],
            target: str, quarters: list[str], fixed: list, user_vars: list[str],
            seed: int, every: int = 10, anchor_cells: dict | None = None,
            meta: dict | None = None) -> dict:
    """The browser payload: draws thinned by ``every``, rounded to DECIMALS.

    m (D, H, n), M (D, Hn, Hn), anchor (D,) the target's h0 value per draw;
    anchor_cells: {variable: (D,) values} other h0 cells pinned per draw;
    fixed: [{h, v, value, months}] the observed cells, conditioned for every draw
    (the page shows them as data, not as editable scenario cells). ``seed`` is
    provenance (it drew the anchors); the engine itself is deterministic.
    ``meta`` may carry ``spread``: the target's factor per step (module docstring).
    """
    D, H, n = m.shape
    keep = np.arange(0, D, every)
    th = theta_blocks(M, H, n)[keep]
    return {
        "version": VERSION, "seed": int(seed), "n_draws": int(keep.size), "H": H, "n": n,
        "order": list(order), "target": target, "quarters": list(quarters),
        "fixed": [{"h": int(f["h"]), "v": f["v"], "value": round(float(f["value"]), 6),
                   "months": f.get("months")} for f in fixed],
        "user_vars": list(user_vars), "user_h": list(range(1, H)),
        "m": np.round(m[keep].reshape(-1), DECIMALS).tolist(),
        "theta": np.round(th.reshape(-1), DECIMALS).tolist(),
        "anchor": np.round(anchor[keep], DECIMALS).tolist(),
        "anchor_cells": [{"h": 0, "v": v, "values": np.round(np.asarray(a)[keep], DECIMALS).tolist()}
                         for v, a in (anchor_cells or {}).items()],
        **(meta or {}),
    }


# --------------------------------------------------------------------------- #
# the reference engine (what scenario_engine.js computes)
# --------------------------------------------------------------------------- #
class Engine:
    """Conditional moments and mixture quantiles from a payload, in numpy."""

    def __init__(self, p: dict):
        D, H, n = p["n_draws"], p["H"], p["n"]
        self.p, self.D, self.H, self.n = p, D, H, n
        self.ix = {v: i for i, v in enumerate(p["order"])}
        self.m = np.asarray(p["m"], dtype=float).reshape(D, H * n)
        self.M = build_M(np.asarray(p["theta"], dtype=float).reshape(D, H, n, n))
        self.S = self.M @ np.transpose(self.M, (0, 2, 1))           # Sigma per draw
        self.anchor = np.asarray(p["anchor"], dtype=float)
        self.spread = np.asarray(p.get("spread") or np.ones(H), dtype=float)
        if self.spread.shape != (H,) or self.spread[0] != 1.0 or (self.spread <= 0).any():
            raise ValueError("spread: one positive factor per step, 1 at h0")
        self.kvec = np.ones(H * n)                                  # factor per flat cell
        self.kvec[[self.cell(h, p["target"]) for h in range(H)]] = self.spread

    def cell(self, h: int, v: str) -> int:
        return h * self.n + self.ix[v]

    def h0_conditions(self) -> tuple[list[int], np.ndarray]:
        """Flat cells and (D, k) values of the always-on conditions: the target's
        h0 anchor, the other per-draw h0 anchors and every observed cell."""
        cells = [self.cell(0, self.p["target"])]
        vals = [self.anchor]
        for a in self.p.get("anchor_cells", []):
            cells.append(self.cell(a["h"], a["v"]))
            vals.append(np.asarray(a["values"], dtype=float))
        for f in self.p["fixed"]:
            cells.append(self.cell(f["h"], f["v"]))
            vals.append(np.full(self.D, float(f["value"])))
        return cells, np.column_stack(vals)

    def _conditions(self, user):
        cells, vals = self.h0_conditions()
        k0 = len(cells)
        for (h, v), x in (user or {}).items():
            if self.cell(h, v) in cells:
                raise ValueError(f"cell ({h}, {v}) is observed data, not a scenario input")
            cells.append(self.cell(h, v))
            vals = np.column_stack([vals, np.full(self.D, float(x))])
        return cells, vals, k0

    def moments(self, user: dict | None = None):
        """Per-draw conditional mean and sd of every cell, (D, H*n) each, and the
        per-draw Mahalanobis d2 of the user's cells.

        ``user``: {(h, variable): value} hard conditions on top of the observed
        ones (a user cell that is observed is refused).
        """
        cells, vals, k0 = self._conditions(user)
        C = np.asarray(cells)
        SC = self.S[:, :, C]                                        # (D, N, q)
        L = np.linalg.cholesky(self.S[:, C][:, :, C])
        y0 = np.linalg.solve(L, (vals - self.m[:, C])[..., None])   # (D, q, 1)
        x = np.linalg.solve(np.transpose(L, (0, 2, 1)), y0)[..., 0]
        mu = self.m + np.einsum("dnq,dq->dn", SC, x)
        V = np.linalg.solve(L, np.transpose(SC, (0, 2, 1)))         # (D, q, N)
        var = np.einsum("dnn->dn", self.S) - np.einsum("dqn,dqn->dn", V, V)
        sd = np.sqrt(np.clip(var, 0.0, None))
        mu[:, C], sd[:, C] = vals, 0.0                              # conditioned: exact
        for c in self._scaled(cells):
            med = mix_quantile(mu[:, c], sd[:, c], 0.5)
            mu[:, c] = med + self.kvec[c] * (mu[:, c] - med)
            sd[:, c] = self.kvec[c] * sd[:, c]
        d2 = np.einsum("dq,dq->d", y0[:, k0:, 0], y0[:, k0:, 0])
        return mu, sd, d2

    def _scaled(self, cells) -> list[int]:
        """The target's free cells whose spread factor is not 1."""
        return [c for c in np.flatnonzero(self.kvec != 1.0) if c not in cells]

    def combination_sd(self, a: np.ndarray, user: dict | None = None) -> np.ndarray:
        """Per-draw conditional sd of the linear combination ``a . y`` of the cells,
        ``a`` (D, H*n) (its weights may differ by draw): sqrt(a'Sa - b'K^-1 b), with
        K the conditioned cells' covariance and b = S[C, :] a. The conditional mean
        is ``(a * mu).sum(1)`` with ``mu`` from :meth:`moments`. With a spread
        factor the combination is of the published path: the weights are scaled."""
        cells, _, _ = self._conditions(user)
        C = np.asarray(cells)
        a = a * self.kvec
        Sa = np.einsum("dij,dj->di", self.S, a)
        L = np.linalg.cholesky(self.S[:, C][:, :, C])
        y = np.linalg.solve(L, Sa[:, C][..., None])[..., 0]
        var = np.einsum("di,di->d", a, Sa) - np.einsum("dq,dq->d", y, y)
        return np.sqrt(np.clip(var, 0.0, None))

    def quantiles(self, mu: np.ndarray, sd: np.ndarray, v: str, qs: dict) -> dict:
        """Mixture quantiles of variable ``v`` at h = 0..H-1: {key: (H,) array}."""
        j = self.ix[v]
        return {k: np.array([mix_quantile(mu[:, h * self.n + j], sd[:, h * self.n + j], q)
                             for h in range(self.H)]) for k, q in qs.items()}

    def solve(self, user: dict | None = None, z: np.ndarray | None = None):
        """Simulated conditional paths (D, H, n), one per draw, and d2: the test
        reference (the published fan uses :meth:`moments`). ``z`` (D, H*n)
        defaults to standard normals seeded by the payload."""
        cells, vals, k0 = self._conditions(user)
        if z is None:
            z = np.random.default_rng(self.p["seed"]).standard_normal((self.D, self.H * self.n))
        w = np.einsum("dij,dj->di", self.M, z)
        C = np.asarray(cells)
        K = self.S[:, C][:, :, C]
        xs = np.linalg.solve(K, (vals - self.m[:, C] - w[:, C])[..., None])[..., 0]
        Y = self.m + w + np.einsum("diq,dq->di", self.S[:, :, C], xs)
        mu, sd, d2 = self.moments(user)
        for c in self._scaled(cells):                               # the median is the scaled one's
            med = mix_quantile(mu[:, c], sd[:, c], 0.5)
            Y[:, c] = med + self.kvec[c] * (Y[:, c] - med)
        return Y.reshape(self.D, self.H, self.n), d2


def presets(engine: Engine, mu: np.ndarray, sd: np.ndarray) -> dict:
    """Per user variable and h = 1..H-1: the model's own unconditional quantile paths
    (median = base; q16/q84 = -/+ 1 sd; q02/q98 = -/+ 2 sd)."""
    return {v: {k: np.round(a[1:], 2).tolist()
                for k, a in engine.quantiles(mu, sd, v, PRESET_Q).items()}
            for v in engine.p["user_vars"]}


def tpn_quantile(p: float, mode: float, s_left: float, s_right: float) -> float:
    """Quantile of a two-piece normal (mode, left and right scales)."""
    from scipy.stats import norm

    w = s_left / (s_left + s_right)                    # P(X <= mode)
    if p <= w:
        return float(mode + s_left * norm.ppf(p / (2.0 * w)))
    return float(mode + s_right * norm.ppf(0.5 + (p - w) / (2.0 * (1.0 - w))))


def presets_from_tpn(rows) -> dict:
    """Preset paths from a TPN table (rows with mode, sigma_left, sigma_right)."""
    return {k: [round(tpn_quantile(q, r["mode"], r["sigma_left"], r["sigma_right"]), 2)
                for r in rows] for k, q in PRESET_Q.items()}


__all__ = ["ncdf", "mix_quantile", "payload", "Engine", "presets", "tpn_quantile",
           "presets_from_tpn", "theta_blocks", "build_M", "PRESET_Q", "VERSION"]
