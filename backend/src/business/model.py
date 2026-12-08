import numpy as np

from .repair import plan
from .selection import CAUSES, MEASUREMENT_SECONDS, frame, learn, posterior


REVIEWS_PER_DAY = 12
QUEUES = ("handoff", "manual_review", "remeasure")


def valid_reading(row):
    return (row["crease_no"] in range(1, 61) and 0 <= row["tear_mm"] <= 100
            and all(row[field] is None or 0 <= row[field] <= 10000 for field in MEASUREMENT_SECONDS))


def fallback(history, candidates, reason):
    """Never abort a mixed batch. Without trustworthy training data every
    candidate is still accounted for exactly once: anything missing a reading
    goes to remeasurement, the rest to manual review."""
    metrics = {
        "selected_measurements": None,
        "training_benches": [],
        "held_out_benches": [],
        "held_out_units": 0,
        "balanced_accuracy": None,
        "majority_baseline": None,
        "seconds_saved_per_unit": 0,
        "history_cause_share": {},
        "estimated_batch_cause_share": {},
        "estimated_batch_units": {},
        "composition_units": len(candidates),
        "history_units": len(history),
        "history_units_used": 0,
        "excluded_history_units": len(history),
        "handoff_threshold": None,
        "calibration_error": None,
        "fallback_reason": reason,
    }
    items = []
    for row in candidates:
        item = {"case_id": row["case_id"], "base": row["base"], "crease_no": row["crease_no"]}
        if not valid_reading(row):
            item.update(action="review_invalid_reading", queue="manual_review")
        else:
            missing = [field for field in MEASUREMENT_SECONDS if row[field] is None]
            if missing:
                item.update(action="remeasure_all_fields", queue="remeasure", fields_to_measure=missing,
                            measurement_seconds=sum(MEASUREMENT_SECONDS[field] for field in missing))
            else:
                item.update(action="insufficient_history_reference", queue="manual_review")
        items.append(item)
    return metrics, items


def calculate(rows, options):
    if set(options) - {"confidence_floor"}:
        raise ValueError("仅支持 confidence_floor")
    floor = options.get("confidence_floor", .82)
    if type(floor) not in (float, int) or not .5 < floor <= .999:
        raise ValueError("confidence_floor 须大于 0.5 且不超过 0.999")
    history = sorted((row for row in rows if row["cohort"] == "history"), key=lambda row: row["case_id"])
    candidates = sorted((row for row in rows if row["cohort"] == "candidate"), key=lambda row: row["case_id"])
    if not candidates:
        raise ValueError("需要至少一台待检相机")

    usable_history = [row for row in history
                      if row["confirmed_cause"] in CAUSES and valid_reading(row)
                      and all(row[field] is not None for field in MEASUREMENT_SECONDS)]
    try:
        estimator, chosen, priors, metrics, low, high, known_bases, threshold = learn(
            usable_history, candidates, floor)
    except ValueError as error:
        metrics, items = fallback(history, candidates, str(error))
    else:
        items = disposition(candidates, estimator, chosen, priors, low, high, known_bases, threshold)
    metrics = {**metrics, "history_units": len(history), "history_units_used": len(usable_history),
               "excluded_history_units": len(history) - len(usable_history)}

    review = [item for item in items if item["queue"] == "manual_review"]
    for index, item in enumerate(sorted(review, key=lambda item: (
            -item.get("confidence", 0.0), item["case_id"]))):
        item["review_day"] = index // REVIEWS_PER_DAY + 1
    metrics.update({
        "queue_counts": {name: sum(1 for item in items if item["queue"] == name) for name in QUEUES},
        "handoff_stations": {station: sum(1 for item in items if item["queue"] == "handoff" and item.get("station") == station)
                             for station in sorted({item.get("station") for item in items if item.get("station")})},
        "review_days": max((item["review_day"] for item in review), default=0),
        "reviews_per_day": REVIEWS_PER_DAY,
    })
    return {"metrics": metrics, "items": items}


def disposition(candidates, estimator, chosen, priors, low, high, known_bases, threshold):
    items = []
    for row in candidates:
        item = {"case_id": row["case_id"], "base": row["base"], "crease_no": row["crease_no"]}
        if not valid_reading(row):
            item.update(action="review_invalid_reading", queue="manual_review")
            items.append(item)
            continue
        missing = [field for field in chosen if row[field] is None]
        if row["base"] not in known_bases:
            item.update(action="inspect_unseen_bellows_base", queue="manual_review")
            if missing:
                item.update(fields_to_measure=missing,
                            measurement_seconds=sum(MEASUREMENT_SECONDS[field] for field in missing))
        elif missing:
            item.update(action="remeasure_selected_fields", queue="remeasure", fields_to_measure=missing,
                        measurement_seconds=sum(MEASUREMENT_SECONDS[field] for field in missing))
        else:
            measured = frame([row], chosen)
            outside = (measured[0] < low) | (measured[0] > high)
            if np.any(outside):
                outside_fields = [field for field, hit in zip(chosen, outside) if hit]
                item.update(action="confirm_outside_calibration", queue="remeasure", outside_fields=outside_fields,
                            fields_to_measure=outside_fields,
                            measurement_seconds=sum(MEASUREMENT_SECONDS[field] for field in outside_fields))
            else:
                probabilities = posterior(estimator, priors, measured)[0]
                highest = int(np.argmax(probabilities))
                cause = str(estimator.classes_[highest])
                certainty = float(probabilities[highest])
                item.update(model_cause=cause, confidence=round(certainty, 5))
                if threshold is not None and certainty >= threshold:
                    item.update(plan(row, cause), queue="handoff")
                elif threshold is None:
                    item.update(action="handoff_uncertified", queue="manual_review")
                else:
                    item.update(action="repeat_darkroom_inspection", queue="manual_review")
        items.append(item)
    return items
