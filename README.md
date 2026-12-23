# ExperimentFlow: A/B Testing Engine

[![tests](https://github.com/HarshitJoshi-KGP/ExperimentFlow-A-B-Testing-Platform/actions/workflows/tests.yml/badge.svg)](https://github.com/HarshitJoshi-KGP/ExperimentFlow-A-B-Testing-Platform/actions/workflows/tests.yml)
[![Live demo](https://img.shields.io/badge/demo-Streamlit-ff4b4b.svg)](https://7ybewph5hujlkzskghg4t8.streamlit.app/)

Assigns users to variants, tracks events, and answers one question: ship, keep the current version, or
wait for more data. REST API and dashboard included.

![Results page](docs/dashboard.png)

## How often is it wrong?

Measured on 20,000 simulated experiments. The control converts at 10%, and results are checked every 50
users per arm, up to the 687 the sample-size calculator recommends for a 5-point effect.

| Decision rule | Ships with no real effect | Ships when the effect is real |
|---|---|---|
| Chi-squared, checked once at the end | 2.6% | 80.5% |
| Chi-squared, checked at every look | 11.4% | 87.6% |
| **Sequential test (SPRT)** | **3.0%** | 71.6% |
| **Combined verdict, checked at every look** | **3.0%** | 74.7% |

* **Peeking is the problem this solves.** Checking a chi-squared test as data arrives makes false
  positives over four times as likely.
* **The sequential test stops early.** It uses 398 users per arm on average when the effect is real, 42%
  fewer than the fixed plan, and 263 when there is none.
* **The price is power.** It catches 72% of real effects, against 80% for the fixed plan.

The first version of the sequential test treated the control rate as known exactly. This simulation
showed that it shipped 15.9% of the time with no effect. It now accounts for noise in both arms.

Reproduce: `python scripts/error_rates.py`. Output: [`results/error_rates.json`](results/error_rates.json).

## How it works

* **Assignment** (`core/assigner.py`): an MD5 hash of user and experiment picks the variant, so a user
  always sees the same one and no lookup is needed.
* **Statistics** (`core/stats.py`): chi-squared for conversion rates, Welch's t-test for amounts, Wilson
  intervals, SPRT for early stopping, and a sample-size calculator.
* **Verdict** (`final_verdict`): the only place that says "ship". It needs significance, the minimum
  sample and the sequential test to agree.

## Run

```bash
pip install -r requirements.txt
streamlit run dashboard/app.py      # creates demo experiments on first start
uvicorn api.routes:app              # API, docs at http://127.0.0.1:8000/docs
```

To host the dashboard on Streamlit Community Cloud, set the main file to `dashboard/app.py`. No secrets
needed. Visitors share one database, which resets when the app restarts.

| Endpoint | What it does |
|---|---|
| `POST /experiments` | Create an experiment |
| `GET /experiments/{id}/assign?user_id=` | Which variant a user gets |
| `POST /track` | Record an event |
| `GET /experiments/{id}/results` | Statistics and verdict |
| `POST /experiments/{id}/stop` | Stop collecting |
| `POST /sample-size` | Users needed for a given effect |

```bash
curl -X POST http://localhost:8000/experiments -H "Content-Type: application/json" \
  -d '{"name": "Button colour", "metric": "checkout", "split": 0.5}'
```

## Test

```bash
pip install -r requirements-dev.txt
python -m pytest
```

17 tests cover assignment, each statistic, the error rates above, the API and every dashboard page.

## Limitations

* The sequential test looks for a fixed 5-point effect. Set it per experiment before real use.
* Error rates were measured at one conversion rate and one effect size.
* No check that traffic split as planned (sample ratio mismatch), and no correction for several metrics.
* SQLite, and no login on the API.
