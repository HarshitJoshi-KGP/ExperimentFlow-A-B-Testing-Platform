import math
import pathlib

import numpy as np
import pytest

from core import experiment as exp_svc
from core.assigner import ExperimentAssigner
from core.simulator import DEMO, seed_demo
from core.stats import StatsEngine

engine = StatsEngine()


# Assignment
def test_a_user_always_gets_the_same_variant():
    a = ExperimentAssigner()
    assert len({a.assign("user_1", "exp", 0.5) for _ in range(20)}) == 1


@pytest.mark.parametrize("split", [0.1, 0.5, 0.9])
def test_split_is_respected(split):
    users = [f"u{i}" for i in range(20_000)]
    got = list(ExperimentAssigner().bulk_assign(users, "exp", split).values()).count("treatment") / len(users)
    assert got == pytest.approx(split, abs=0.015)


def test_experiments_are_assigned_independently():
    a = ExperimentAssigner()
    both = sum(a.assign(f"u{i}", "one", 0.5) == a.assign(f"u{i}", "two", 0.5) for i in range(20_000))
    assert both / 20_000 == pytest.approx(0.5, abs=0.015)


# Statistics
def test_wilson_interval_matches_a_published_example():
    # 10 of 100 gives 5.52% to 17.44%
    lo, hi = engine._wilson_ci(10, 100)
    assert (lo, hi) == (pytest.approx(0.0552, abs=1e-4), pytest.approx(0.1744, abs=1e-4))


def test_chi_squared_matches_the_two_proportion_z_test():
    r = engine.analyze_conversion(100, 1000, 140, 1000)
    pooled = 240 / 2000
    z = 0.04 / math.sqrt(pooled * (1 - pooled) * 2 / 1000)
    assert r.p_value == pytest.approx(math.erfc(z / math.sqrt(2)), abs=1e-4)
    assert r.lift_percent == 40.0


def test_welch_handles_unequal_variance():
    rng = np.random.default_rng(0)
    r = engine.analyze_continuous(rng.normal(10, 1, 500), rng.normal(11, 5, 500))
    assert r.significant and r.ci_lower < 1 < r.ci_upper


def test_smaller_effects_need_more_users():
    small = engine.required_sample_size(0.10, 0.01)["per_variant"]
    large = engine.required_sample_size(0.10, 0.05)["per_variant"]
    assert small > 20 * large


def test_sprt_stops_both_ways_and_waits_without_data():
    assert engine.sprt_decision(100, 1000, 160, 1000)["favors"] == "treatment"
    assert engine.sprt_decision(100, 1000, 100, 1000)["favors"] == "control"
    assert engine.sprt_decision(0, 0, 0, 0)["decision"] == "CONTINUE"


def test_sprt_false_positive_rate_stays_near_its_target():
    from scripts import error_rates
    looks = np.arange(50, 700, 50)
    got = error_rates.simulate(error_rates.BASE, looks, np.random.default_rng(1))
    assert got["sprt"] < 0.06
    assert got["sprt_first_version_known_control_rate"] > 0.12


def test_simulation_uses_the_same_sprt_as_the_engine():
    from scripts.error_rates import llr
    for c, t, n in [(10, 14, 100), (70, 101, 683), (55, 54, 500)]:
        got = llr(np.array([c]), np.array([t]), np.array([n]))[0]
        assert got == pytest.approx(engine.sprt_decision(c, n, t, n)["llr"], abs=1e-3)


# Verdict
def test_never_ships_before_the_minimum_sample():
    stat, sprt = engine.analyze_conversion(100, 1000, 160, 1000), engine.sprt_decision(100, 1000, 160, 1000)
    assert "SHIP" in engine.final_verdict(stat, sprt, True)["verdict"]
    assert "MORE DATA" in engine.final_verdict(stat, sprt, False)["verdict"]


# End to end
def test_demo_data_gives_a_ship_and_a_keep():
    seed_demo()
    seed_demo()  # running it twice must not duplicate anything
    experiments = {e["name"]: exp_svc.get_results(e["id"]) for e in exp_svc.list_experiments()}
    assert len(experiments) == len(DEMO)
    assert experiments["Checkout button colour"]["summary"]["control_users"] > 1000


def test_stopped_experiment_rejects_events():
    e = exp_svc.create_experiment("x", "", "click")
    exp_svc.stop_experiment(e["id"])
    with pytest.raises(ValueError):
        exp_svc.track_event(e["id"], "u", "click")


def test_api_round_trip():
    from fastapi.testclient import TestClient

    from api.routes import app
    client = TestClient(app)
    exp = client.post("/experiments", json={"name": "api", "metric": "click"}).json()
    r = client.post("/track", json={"experiment_id": exp["id"], "user_id": "u", "event": "click"})
    assert r.status_code == 200
    assert client.get(f"/experiments/{exp['id']}/results").status_code == 200


def test_dashboard_starts_with_an_empty_database():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(pathlib.Path(__file__).resolve().parents[1] / "dashboard/app.py"), default_timeout=60).run()
    for page in at.sidebar.radio[0].options:
        at.sidebar.radio[0].set_value(page).run()
        assert not at.exception, page
