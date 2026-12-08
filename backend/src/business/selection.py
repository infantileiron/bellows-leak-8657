from collections import Counter

import numpy as np
from sklearn.feature_selection import mutual_info_classif
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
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

# A prior estimate needs enough candidate records before it is trusted; below
# this the batch composition is reported as uniform instead of over-fit.
MIN_PRIOR_UNITS = 24
# Automatic handoff is only certified when the leave-one-bench-out error rate,
# re-weighted to the current batch, stays under this bound with 90% confidence.
# The business ceiling is 8%; the extra slack absorbs the unseen batch-to-batch
# variation that cross-validation alone cannot observe.
CALIBRATION_TARGET = 0.05
CALIBRATION_Z = 1.28
MIN_CALIBRATION_WEIGHT = 20.0


def upper_error_bound(error, effective):
    """Wilson score upper bound; unlike a normal approximation it stays honest
    when the accepted subset is small or has seen no error yet."""
    if effective <= 1:
        return 1.0
    centre = error + CALIBRATION_Z ** 2 / (2 * effective)
    spread = CALIBRATION_Z * np.sqrt(max(error * (1 - error), 0.0) / effective
                                     + CALIBRATION_Z ** 2 / (4 * effective ** 2))
    return (centre + spread) / (1 + CALIBRATION_Z ** 2 / effective)


def frame(rows, fields):
    return np.asarray([[row[field] for field in fields] for row in rows], dtype=float)


def candidate_matrix(rows, fields):
    matrix = np.empty((len(rows), len(fields)), dtype=float)
    for index, row in enumerate(rows):
        for column, field in enumerate(fields):
            value = row[field]
            matrix[index, column] = np.nan if value is None else value
    return matrix


def log_density(estimator, values):
    variance = np.maximum(estimator.var_, 1e-9)
    return (-0.5 * np.sum(np.log(2 * np.pi * variance), axis=1)[None, :]
            - 0.5 * np.sum((values[:, None, :] - estimator.theta_[None, :, :]) ** 2 / variance[None, :, :],
                           axis=2))


def softmax(logits):
    shifted = logits - logits.max(axis=1, keepdims=True)
    exponent = np.exp(shifted)
    return exponent / exponent.sum(axis=1, keepdims=True)


def posterior(estimator, priors, values):
    return softmax(log_density(estimator, values) + np.log(priors)[None, :])


def estimate_priors(estimator, values):
    """Estimate the current batch's cause mix instead of reusing the history
    mix. History over-represents pinholes, and GaussianNB would otherwise keep
    labelling boundary seams and gaskets as pinholes."""
    uniform = np.full(len(estimator.classes_), 1 / len(estimator.classes_))
    if len(values) < MIN_PRIOR_UNITS:
        return uniform
    logits = log_density(estimator, values)
    priors = uniform.copy()
    for _ in range(200):
        responsibilities = softmax(logits + np.log(priors)[None, :])
        updated = (responsibilities.sum(axis=0) + 1.0) / (len(values) + len(priors))
        converged = np.max(np.abs(updated - priors)) < 1e-9
        priors = updated
        if converged:
            break
    return priors


def calibrated_threshold(estimator, priors, matrix, labels, groups, train, floor):
    """Pick the lowest probability floor whose leave-one-bench-out error,
    re-weighted to the batch mix, certifies an upper bound under the target."""
    classes = estimator.classes_
    benches = sorted(set(groups[train]))
    if len(benches) < 2:
        return None, None
    splitter = GroupKFold(n_splits=min(5, len(benches)))
    train_matrix, train_labels, train_groups = matrix[train], labels[train], groups[train]
    logits = np.empty((len(train_labels), len(classes)))
    for fit, held in splitter.split(train_matrix, train_labels, groups=train_groups):
        fold = GaussianNB().fit(train_matrix[fit], train_labels[fit])
        if set(fold.classes_) != set(classes):
            return None, None
        order = [list(fold.classes_).index(cause) for cause in classes]
        logits[held] = log_density(fold, train_matrix[held])[:, order]
    frequencies = np.asarray([np.count_nonzero(train_labels == cause) for cause in classes], dtype=float)
    if np.any(frequencies < 2):
        return None, None
    # Re-weight each training record by how common its cause is expected to be
    # in the current batch relative to how common it was in training.
    class_weights = priors * len(train_labels) / frequencies
    weights = np.asarray([class_weights[list(classes).index(cause)] for cause in train_labels])
    probabilities = softmax(logits + np.log(priors)[None, :])
    certainty = probabilities.max(axis=1)
    predicted = classes[probabilities.argmax(axis=1)]
    for threshold in np.arange(floor, 1.0, 0.002):
        accepted = certainty >= threshold
        weight = weights[accepted].sum()
        if weight < MIN_CALIBRATION_WEIGHT:
            continue
        effective = weight ** 2 / np.square(weights[accepted]).sum()
        error = weights[accepted][predicted[accepted] != train_labels[accepted]].sum() / weight
        upper = upper_error_bound(error, effective)
        if upper <= CALIBRATION_TARGET:
            return float(threshold), float(error)
    return None, None


def cause_share(classes, weights):
    return {str(cause): round(float(weight), 5) for cause, weight in zip(classes, weights)}


def learn(history, candidates, floor):
    groups = np.asarray([row["bench"] for row in history])
    labels = np.asarray([row["confirmed_cause"] for row in history])
    if len(set(groups)) < 6 or len(history) < 90 or set(labels) != CAUSES:
        raise ValueError("至少需要 6 台历史暗箱、90 条完整训练样本及三类拆机根因")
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
    known_bases = {row["base"] for row in history}

    eligible = np.all(np.isfinite(candidate_matrix(candidates, chosen)), axis=1)
    eligible &= np.asarray([row["base"] in known_bases for row in candidates])
    candidate_values = candidate_matrix(candidates, chosen)
    priors = estimate_priors(estimator, candidate_values[eligible])
    threshold, calibration_error = calibrated_threshold(estimator, priors, matrix, labels, groups, train, floor)

    metrics = {
        "selected_measurements": chosen,
        "selection_votes": dict(votes),
        "training_benches": used,
        "held_out_benches": sorted(set(groups[test])),
        "held_out_units": len(test),
        "balanced_accuracy": round(float(balanced_accuracy_score(labels[test], estimator.predict(matrix[test]))), 5),
        "majority_baseline": round(float(balanced_accuracy_score(labels[test], [majority] * len(test))), 5),
        "seconds_saved_per_unit": sum(cost for field, cost in MEASUREMENT_SECONDS.items() if field not in chosen),
        "history_cause_share": cause_share(
            estimator.classes_, np.asarray([np.mean(labels == cause) for cause in estimator.classes_])),
        "estimated_batch_cause_share": cause_share(estimator.classes_, priors),
        "estimated_batch_units": {
            str(cause): int(round(prior * np.count_nonzero(eligible)))
            for cause, prior in zip(estimator.classes_, priors)
        },
        "composition_units": int(np.count_nonzero(eligible)),
        "handoff_threshold": threshold,
        "calibration_error": None if calibration_error is None else round(calibration_error, 5),
        "fallback_reason": None,
    }
    return estimator, chosen, priors, metrics, low - margin, high + margin, known_bases, threshold
