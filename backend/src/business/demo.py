from random import Random


CAUSE_MEANS = {
    "pinhole": (13, 2, 3),
    "seam": (4, 16, 4),
    "gasket": (3, 4, 17),
}


def rows():
    rng = Random(4806)
    result = []
    for bench in range(7):
        for index in range(30):
            cause = tuple(CAUSE_MEANS)[index % 3]
            dark, seam, board = [round(max(0.1, rng.gauss(mean + bench * .09, 1.2)), 3)
                                 for mean in CAUSE_MEANS[cause]]
            record = {"case_id": f"QB-H{bench:02d}{index:02d}", "cohort": "history", "bench": f"dark-{bench}",
                      "base": "coated_cloth" if index % 2 else "leather", "crease_no": 1 + index % 7,
                      "dark_dots": dark, "seam_halo": seam, "board_halo": board,
                      "pressure_pct": round(rng.uniform(4, 23), 3),
                      "ambient_lux": round(rng.uniform(.10, 2.20), 3),
                      "bellows_depth_cm": round(rng.uniform(9, 24), 3),
                      "tear_mm": round(rng.uniform(.5, 6.0), 2), "confirmed_cause": cause}
            result.append(record)
    candidates = [
        ("coated_cloth", 4, 12.5, 2.3, 2.2, 2.4),
        ("leather", 2, 3.8, 16.0, 4.0, 4.3),
        ("coated_cloth", 5, 2.0, 3.5, 17.4, .8),
        ("rubberized_silk", 4, 12.5, 2.3, 2.2, 2.4),
        ("leather", 1, None, 2.2, 3.3, 1.7),
        ("leather", 4, 12.7, 2.8, 2.5, 9.2),
        ("coated_cloth", 6, 92, 2.2, 2.5, 2.8),
    ]
    for index, (material, crease, dark, seam, board, tear) in enumerate(candidates, start=1):
        result.append({"case_id": f"QB-{index:02d}", "cohort": "candidate", "bench": "dark-current",
                       "base": material, "crease_no": crease, "dark_dots": dark, "seam_halo": seam,
                       "board_halo": board, "pressure_pct": None, "ambient_lux": None, "bellows_depth_cm": None,
                       "tear_mm": tear, "confirmed_cause": None})
    return result
