import math
from collections import Counter

import pytest

from src.business.demo import rows
from src.business.model import calculate


def day_three(candidate_count=5000, seed=4806, noise=2.2):
    from random import Random
    rng = Random(seed)
    means = {"pinhole": (11.5, 4.2, 4.1), "seam": (4.6, 11.0, 4.4), "gasket": (4.3, 4.8, 11.2)}
    mixture = ("pinhole", "pinhole", "pinhole", "pinhole", "seam", "gasket")
    result, truth = [], {}
    for bench in range(6):
        for index in range(90):
            cause = mixture[index % 6]
            dark, seam, board = [round(max(.1, rng.gauss(mean + bench * .5, noise), 3)) for mean in means[cause]]
            result.append({"case_id": f"H{bench:02d}{index:03d}", "cohort": "history", "bench": f"dark-{bench}",
                           "base": "coated_cloth" if index % 2 else "leather", "crease_no": 1 + index % 7,
                           "dark_dots": dark, "seam_halo": seam, "board_halo": board,
                           "pressure_pct": round(rng.uniform(4, 23), 3), "ambient_lux": round(rng.uniform(.1, 2.2), 3),
                           "bellows_depth_cm": round(rng.uniform(9, 24), 3),
                           "tear_mm": round(rng.uniform(.5, 6), 2), "confirmed_cause": cause})
    for index in range(candidate_count):
        cause = ("pinhole", "seam", "gasket")[index % 3]
        dark, seam, board = [round(max(.1, rng.gauss(mean, noise), 3)) for mean in means[cause]]
        case_id = f"C{index:05d}"
        record = {"case_id": case_id, "cohort": "candidate", "bench": "dark-current",
                  "base": "coated_cloth" if index % 2 else "leather", "crease_no": 1 + index % 7,
                  "dark_dots": dark, "seam_halo": seam, "board_halo": board,
                  "pressure_pct": None, "ambient_lux": None, "bellows_depth_cm": None,
                  "tear_mm": round(rng.uniform(.5, 6), 2), "confirmed_cause": None}
        if index % 24 == 0:
            record["seam_halo"] = None
        if index % 100 == 0:
            record["base"] = "rubberized_silk"
        truth[case_id] = cause
        result.append(record)
    return result, truth


def test_demo_batch_splits_into_three_queues():
    result = calculate(rows(), {})
    items = result["items"]
    assert len(items) == 7
    assert sum(result["metrics"]["queue_counts"].values()) == 7
    handoff = [item for item in items if item["queue"] == "handoff"]
    assert all(item.get("station") for item in handoff)
    assert {item["case_id"] for item in items if item["queue"] != "handoff"} >= {"QB-04", "QB-05", "QB-07"}


def test_imbalanced_history_no_longer_favours_pinholes():
    result = calculate(rows(), {})
    metrics = result["metrics"]
    assert metrics["history_cause_share"]["pinhole"] == pytest.approx(1 / 3, abs=.01)
    day_three_rows, truth = day_three(candidate_count=600)
    result = calculate(day_three_rows, {})
    metrics = result["metrics"]
    assert metrics["history_cause_share"]["pinhole"] > .6
    assert metrics["estimated_batch_cause_share"]["pinhole"] < .45
    handoff = [item for item in result["items"] if item["queue"] == "handoff"]
    assert handoff
    wrong = sum(1 for item in handoff if truth[item["case_id"]] != item["model_cause"])
    assert wrong / len(handoff) <= .08


def test_missing_readings_and_unseen_bases_do_not_abort_or_lose_records():
    rows_in, truth = day_three(candidate_count=600, noise=2.0)
    result = calculate(rows_in, {})
    items = result["items"]
    assert len(items) == 600
    assert len({item["case_id"] for item in items}) == 600
    assert sum(1 for item in items if item["action"] == "inspect_unseen_bellows_base") == 6
    remeasure = [item for item in items if item["queue"] == "remeasure"]
    assert all(item["action"] in {"remeasure_selected_fields", "confirm_outside_calibration"} for item in remeasure)
    assert all(item["fields_to_measure"] for item in remeasure)


def test_manual_review_is_capped_at_twelve_per_day():
    result = calculate(rows(), {})
    review = [item for item in result["items"] if item["queue"] == "manual_review"]
    days = Counter(item["review_day"] for item in review)
    assert all(count <= 12 for count in days.values())
    assert result["metrics"]["review_days"] == max(days, default=0)


def test_batch_completes_when_history_is_unusable():
    demo = rows()
    for row in demo:
        if row["cohort"] == "history":
            row["confirmed_cause"] = "unclear"
            row["pressure_pct"] = None
    result = calculate(demo, {})
    items = result["items"]
    assert len(items) == 7
    assert result["metrics"]["fallback_reason"]
    assert result["metrics"]["queue_counts"]["handoff"] == 0
    assert sum(result["metrics"]["queue_counts"].values()) == 7


def test_large_batch_stays_within_time_and_memory():
    from time import perf_counter
    from tracemalloc import get_traced_memory, start, stop

    demo, _ = day_three(candidate_count=5000)
    start()
    began = perf_counter()
    result = calculate(demo, {})
    elapsed = perf_counter() - began
    _, peak = get_traced_memory()
    stop()
    assert len(result["items"]) == 5000
    assert elapsed < 60
    assert peak < 1024 * 1024 * 1024
