"""
How often does each decision rule get it wrong? Measured by simulation.

    python scripts/error_rates.py        # writes results/error_rates.json

Each simulated experiment has a 10% control rate and is checked after every 50 users per
arm, up to the fixed sample size the calculator recommends for a +5 point effect.

* no real effect: a "ship" is a false positive (target 5% for the SPRT, 2.5% for chi-squared,
  whose 5% is split between better and worse)
* real +5 point effect: a "ship" is a correct call (target 80%)
"""
import json
import os
import sys

import numpy as np
from scipy import stats as sp

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.stats import StatsEngine  # noqa: E402

BASE, MDE, ALPHA, BETA, STEP, RUNS = 0.10, 0.05, 0.05, 0.20, 50, 20_000


def llr(c, t, n):
    """Vectorised copy of StatsEngine.sprt_decision's log-likelihood ratio (tests compare the two)."""
    pooled = (c + t) / (2 * n)
    var = 2 * pooled * (1 - pooled) / n
    top = MDE * ((t - c) / n - MDE / 2)
    return np.divide(top, var, out=np.zeros_like(var), where=var > 0)


def llr_known_control(c, t, n):
    """The project's first version: a one-sample test that takes the control rate as exact."""
    p0 = np.clip(c / n, 1e-9, 1 - 1e-9)
    p1 = np.clip(p0 + MDE, 1e-6, 1 - 1e-6)
    out = t * np.log(p1 / p0) + (n - t) * np.log((1 - p1) / (1 - p0))
    return np.where((c == 0) | (c == n), 0.0, out)


def p_value(c, t, n):
    """Chi-squared test without correction, as in StatsEngine.analyze_conversion."""
    pooled = (c + t) / (2 * n)
    var = 2 * pooled * (1 - pooled) / n
    z2 = np.divide(((t - c) / n) ** 2, var, out=np.zeros_like(var), where=var > 0)
    return sp.chi2.sf(z2, 1)


def simulate(rate_t, looks, rng):
    sizes = np.diff(np.concatenate([[0], looks]))
    c = rng.binomial(sizes, BASE, (RUNS, len(looks))).cumsum(1)
    t = rng.binomial(sizes, rate_t, (RUNS, len(looks))).cumsum(1)
    better = (p_value(c, t, looks) < ALPHA) & (t > c)

    def sequential(ratio):
        up, down = ratio >= np.log((1 - BETA) / ALPHA), ratio <= np.log(BETA / (1 - ALPHA))
        stop_up, stop_down = (np.where(h.any(1), h.argmax(1), len(looks)) for h in (up, down))
        users = looks[np.minimum(np.minimum(stop_up, stop_down), len(looks) - 1)]
        return up, float((stop_up < stop_down).mean()), float(users.mean())

    up, sprt, users = sequential(llr(c, t, looks))
    _, old_sprt, _ = sequential(llr_known_control(c, t, looks))
    combined = better & up & (looks >= 200)
    return {
        "chi_squared_checked_once_at_the_end": float(better[:, -1].mean()),
        "chi_squared_checked_at_every_look": float(better.any(1).mean()),
        "sprt": sprt,
        "sprt_first_version_known_control_rate": old_sprt,
        "combined_verdict_at_every_look": float(combined.any(1).mean()),
        "sprt_mean_users_per_arm": users,
    }


def main():
    fixed_n = StatsEngine().required_sample_size(BASE, MDE, ALPHA, 1 - BETA)["per_variant"]
    looks = np.unique(np.append(np.arange(STEP, fixed_n, STEP), fixed_n))
    rng = np.random.default_rng(0)
    report = {
        "settings": {"control_rate": BASE, "effect_points": MDE * 100, "users_per_arm": fixed_n,
                     "looks": len(looks), "simulated_experiments": RUNS},
        "ships_when_there_is_no_effect": simulate(BASE, looks, rng),
        "ships_when_the_effect_is_real": simulate(BASE + MDE, looks, rng),
    }
    os.makedirs("results", exist_ok=True)
    with open("results/error_rates.json", "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
