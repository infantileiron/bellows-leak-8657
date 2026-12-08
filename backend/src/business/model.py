import numpy as np

from .repair import plan
from .selection import CAUSES, MEASUREMENT_SECONDS, frame, learn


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
    for row in rows:
        if (row["crease_no"] not in range(1, 61) or not 0 <= row["tear_mm"] <= 100
                or any(row[field] is not None and not 0 <= row[field] <= 10000 for field in MEASUREMENT_SECONDS)):
            raise ValueError(f"记录 {row['case_id']} 的折脊、针孔尺寸或测项超出物理范围")
        if row["cohort"] == "history" and row["confirmed_cause"] not in CAUSES:
            raise ValueError(f"历史记录 {row['case_id']} 缺少拆机根因")
    estimator, chosen, metrics, low, high, known_bases = learn(history)
    items = []
    for row in candidates:
        item = {"case_id": row["case_id"], "base": row["base"], "crease_no": row["crease_no"]}
        missing = [field for field in chosen if row[field] is None]
        if row["base"] not in known_bases:
            item["action"] = "inspect_unseen_bellows_base"
        elif missing:
            item.update(action="remeasure_selected_fields", fields_to_measure=missing,
                        measurement_seconds=sum(MEASUREMENT_SECONDS[field] for field in missing))
        else:
            measured = frame([row], chosen)
            outside = (measured[0] < low) | (measured[0] > high)
            if np.any(outside):
                item.update(action="confirm_outside_calibration", outside_fields=[field for field, hit in zip(chosen, outside) if hit])
            else:
                probabilities = estimator.predict_proba(measured)[0]
                highest = int(np.argmax(probabilities))
                cause = str(estimator.classes_[highest])
                certainty = float(probabilities[highest])
                item.update(model_cause=cause, confidence=round(certainty, 5))
                if certainty >= floor:
                    item.update(plan(row, cause))
                else:
                    item["action"] = "repeat_darkroom_inspection"
        items.append(item)
    return {"metrics": metrics, "items": items}
