"""Quantitative pricers for the specific contest question shapes.

Pure math (scipy + numpy) — NO I/O, so each pricer is unit-testable and the
parameters (the Poisson rates) are supplied by callers from live data. The
question grammar reduces to a small set of closed forms:

  "N or more X"                -> Poisson survival         P(X >= N)
  "team A more X than team B"   -> Skellam (Poisson diff)   P(A - B >= 1)
  "both teams score AND >=N"    -> bivariate Poisson tail   (enumerated)

Rates (lambdas) come from the market (supremacy + total -> goal rates) and,
for stat counts, from team rate feeds; this module just turns rates into
probabilities. Everything is anchored, auditable, and deterministic.
"""
from __future__ import annotations

import numpy as np
from scipy.stats import poisson, skellam

# Empirical share of a match's events landing in the FIRST half. Soccer is
# slightly back-loaded: more goals/shots/corners/cards arrive after the break
# as legs tire and games open up. Defaults are league-stable priors; callers
# may override per stat. (cards especially: ~37% H1 / 63% H2.)
H1_SHARE = {
    "goals": 0.45, "shots": 0.47, "sot": 0.47, "corners": 0.48,
    "cards": 0.37, "fouls": 0.49, "offsides": 0.48,
}


def clip(p: float, lo: float = 0.01, hi: float = 0.99) -> float:
    return float(min(hi, max(lo, p)))


def prob_n_or_more(lam: float, n: int) -> float:
    """P(X >= n), X ~ Poisson(lam). 'N or more total cards/corners/offsides'."""
    if n <= 0:
        return 1.0
    return float(poisson.sf(n - 1, lam))


def prob_a_more_than_b(lam_a: float, lam_b: float, by: int = 1) -> float:
    """P(A - B >= by) for independent A~Pois(lam_a), B~Pois(lam_b).

    'Will A have more fouls/corners/SOT than B?' is strictly-greater => by=1
    (the difference is an integer, so >0 is >=1). Skellam is the exact pmf of
    the difference of two Poissons — no simulation needed."""
    return float(skellam.sf(by - 1, lam_a, lam_b))


def prob_btts(lam_h: float, lam_a: float) -> float:
    """P(both teams score) = P(home>=1)P(away>=1), independent Poisson goals."""
    return float((1 - np.exp(-lam_h)) * (1 - np.exp(-lam_a)))


def _score_grid(lam_h: float, lam_a: float, kmax: int = 12) -> np.ndarray:
    """Joint pmf grid P(home=i, away=j) for i,j in [0,kmax], independent."""
    ph = poisson.pmf(np.arange(kmax + 1), lam_h)
    pa = poisson.pmf(np.arange(kmax + 1), lam_a)
    return np.outer(ph, pa)


def prob_btts_and_total(lam_h: float, lam_a: float, n: int,
                        kmax: int = 12) -> float:
    """P(home>=1 AND away>=1 AND home+away>=n). 'Both teams score AND the
    match has N or more total goals.' Enumerated over the joint grid."""
    g = _score_grid(lam_h, lam_a, kmax)
    i = np.arange(kmax + 1)[:, None]
    j = np.arange(kmax + 1)[None, :]
    mask = (i >= 1) & (j >= 1) & (i + j >= n)
    return float(g[mask].sum())


def prob_penalty_or_red(pen_rate: float, red_rate: float) -> float:
    """P(a penalty awarded OR a red card shown) = 1 - P(neither), treating the
    two as independent Poisson-rare events over the match. Rates are expected
    counts per match (e.g. pen_rate~0.25, red_rate~0.12 league-wide)."""
    p_no_pen = np.exp(-pen_rate)
    p_no_red = np.exp(-red_rate)
    return float(1 - p_no_pen * p_no_red)


if __name__ == "__main__":
    # smoke checks against hand figures
    print("P(>=2 cards | lam=3.8) =", round(prob_n_or_more(3.8, 2), 4))
    print("P(A>B | 5.5 vs 4.8 corners) =", round(prob_a_more_than_b(5.5, 4.8), 4))
    print("BTTS (1.6,1.1) =", round(prob_btts(1.6, 1.1), 4))
    print("BTTS & >=3 goals (1.6,1.1) =", round(prob_btts_and_total(1.6, 1.1, 3), 4))
    print("penalty or red (0.25,0.12) =", round(prob_penalty_or_red(0.25, 0.12), 4))
    # sanity: BTTS&>=2 must equal plain BTTS (every BTTS match has >=2 goals)
    a = prob_btts(1.6, 1.1); b = prob_btts_and_total(1.6, 1.1, 2)
    assert abs(a - b) < 1e-6, (a, b)   # grid truncation at kmax
    print("invariant BTTS == BTTS&>=2 : OK")
