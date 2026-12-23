"""
Simulated traffic for demos.

    python -m core.simulator
"""
import random

from core import experiment as exp_svc
from core.assigner import ExperimentAssigner
from core.database import get_conn, init_db, new_id, now_iso

DEMO = [
    # name, hypothesis, users, control rate, treatment rate
    ("New homepage headline", "A clearer headline gets more people to check out", 300, 0.12, 0.15),
    ("Shorter sign-up form", "Fewer fields get more people to finish checkout", 1200, 0.08, 0.08),
    ("Checkout button colour", "An orange button gets more people to check out", 3000, 0.10, 0.15),
]


def simulate(name, hypothesis, n_users, control_rate, treatment_rate, seed=42) -> str:
    """Create an experiment and give every user a page view and maybe a purchase."""
    rng = random.Random(f"{seed}:{name}")
    exp = exp_svc.create_experiment(name, hypothesis, metric="checkout", split=0.5, min_samples=200)
    assigner, rows = ExperimentAssigner(), []
    for i in range(n_users):
        user = f"user_{i:05d}"
        variant = assigner.assign(user, exp["id"], exp["split"])
        rows.append((new_id(), exp["id"], user, variant, "page_view", 1.0, now_iso()))
        if rng.random() < (treatment_rate if variant == "treatment" else control_rate):
            rows.append((new_id(), exp["id"], user, variant, "checkout", round(rng.uniform(20, 120), 2), now_iso()))
    conn = get_conn()
    conn.executemany(
        "INSERT INTO experiment_events (id, experiment_id, user_id, variant, event, value, timestamp)"
        " VALUES (?,?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()
    return exp["id"]


def seed_demo():
    init_db()
    existing = {e["name"] for e in exp_svc.list_experiments()}
    for row in DEMO:
        if row[0] not in existing:
            simulate(*row)


if __name__ == "__main__":
    seed_demo()
    print("Demo experiments ready. Run: streamlit run dashboard/app.py")
