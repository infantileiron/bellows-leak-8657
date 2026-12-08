from collections import Counter

import numpy as np
from sklearn.feature_selection import mutual_info_classif
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.naive_bayes import GaussianNB


MEASUREMENT_SECONDS = {
    "dark_dots": 28,
    "seam_halo": 22,
    "board_halo": 24,
    "pressure_pct": 54,
    "ambient_lux": 12,
    "bellows_depth_cm": 15,
}
CAUSES = {"pinhole", "seam", "gasket"}


def frame(rows, fields):
    return np.asarray([[row[field] for field in fields] for row in rows], dtype=float)


def learn(history):
    groups = np.asarray([row["bench"] for row in history])
    labels = np.asarray([row["confirmed_cause"] for row in history])
    if len(set(groups)) < 6 or len(history) < 90 or set(labels) != CAUSES:
        raise ValueError("至少需要 6 台历史暗箱、90 条训练样本及三类拆机根因")
    values = frame(history, MEASUREMENT_SECONDS)
    if not np.all(np.isfinite(values)):
        raise ValueError("历史样本需完成全部六个测项")
    train, test = next(GroupShuffleSplit(n_splits=1, test_size=.28, random_state=48).split(values, groups=groups))
    votes, rank_total = Counter(), Counter()
    fields = tuple(MEASUREMENT_SECONDS)
    used = sorted(set(groups[train]))
    for index, bench in enumerate(used):
        slot = train[groups[train] == bench]
        if any(np.count_nonzero(labels[slot] == cause) < 4 for cause in CAUSES):
            raise ValueError(f"{bench} 的每类根因需至少 4 台记录")
        scores = mutual_info_classif(values[slot], labels[slot], random_state=4806 + index)
        order = sorted(range(len(fields)), key=lambda field: (-scores[field], MEASUREMENT_SECONDS[fields[field]], fields[field]))
        for rank, field in enumerate(order, start=1):
            rank_total[fields[field]] += rank
        for field in order[:3]:
            votes[fields[field]] += 1
    chosen = sorted(fields, key=lambda field: (-votes[field], rank_total[field], MEASUREMENT_SECONDS[field], field))[:3]
    if min(votes[field] for field in chosen) * 2 < len(used) or set(labels[test]) != CAUSES:
        raise ValueError("稳定测项票数或留出台架根因覆盖不足")
    matrix = values[:, [fields.index(field) for field in chosen]]
    estimator = GaussianNB().fit(matrix[train], labels[train])
    majority = min(CAUSES, key=lambda cause: (-np.count_nonzero(labels[train] == cause), cause))
    low, high = matrix[train].min(axis=0), matrix[train].max(axis=0)
    margin = .10 * (high - low)
    metrics = {
        "selected_measurements": chosen,
        "selection_votes": dict(votes),
        "training_benches": used,
        "held_out_benches": sorted(set(groups[test])),
        "held_out_units": len(test),
        "balanced_accuracy": round(float(balanced_accuracy_score(labels[test], estimator.predict(matrix[test]))), 5),
        "majority_baseline": round(float(balanced_accuracy_score(labels[test], [majority] * len(test))), 5),
        "seconds_saved_per_unit": sum(cost for field, cost in MEASUREMENT_SECONDS.items() if field not in chosen),
    }
    return estimator, chosen, metrics, low - margin, high + margin, {history[i]["base"] for i in train}
