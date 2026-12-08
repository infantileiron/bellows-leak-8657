import json

from sqlalchemy import func, select

from src.accounts import accounts, ensure_account, get_account
from src.business.demo import rows
from src.csv_input import canonicalize
from src.datasets import save_dataset
from src.security import ROLES, hash_password
from src.storage import engine, initialize

PASSWORD = "Yangfan-demo-2026"


def seed():
    demo = canonicalize(rows())
    with engine.begin() as conn:
        for role in ROLES:
            email = f"{role}@demo.local"
            if get_account(conn, email) is None:
                ensure_account(conn, email, role, hash_password(PASSWORD))
        dataset, _ = save_dataset(conn, "demo.csv", demo, "seed")
        count = conn.execute(select(func.count()).select_from(accounts)).scalar_one()
    return {"accounts": count, "dataset_id": dataset["id"], "size": len(demo),
            "checksum": dataset["checksum"]}


def imbalanced():
    """Day-three intake: history is two-thirds pinhole, but this batch is
    split roughly evenly across pinhole, seam and gasket."""
    from random import Random
    rng = Random(4806)
    means = {"pinhole": (11.5, 4.2, 4.1), "seam": (4.6, 11.0, 4.4), "gasket": (4.3, 4.8, 11.2)}
    result = []
    for bench in range(6):
        for index in range(90):
            cause = ("pinhole", "pinhole", "pinhole", "pinhole", "seam", "gasket")[index % 6]
            dark, seam, board = [round(max(.1, rng.gauss(mean + bench * .5, 2.2)), 3)
                                 for mean in means[cause]]
            result.append({"case_id": f"DAY3-H{bench:02d}{index:02d}", "cohort": "history",
                           "bench": f"dark-{bench}", "base": "coated_cloth" if index % 2 else "leather",
                           "crease_no": 1 + index % 7, "dark_dots": dark, "seam_halo": seam,
                           "board_halo": board, "pressure_pct": round(rng.uniform(4, 23), 3),
                           "ambient_lux": round(rng.uniform(.10, 2.20), 3),
                           "bellows_depth_cm": round(rng.uniform(9, 24), 3),
                           "tear_mm": round(rng.uniform(.5, 6.0), 2), "confirmed_cause": cause})
    for index in range(5000):
        cause = ("pinhole", "seam", "gasket")[index % 3]
        dark, seam, board = [round(max(.1, rng.gauss(mean, 2.2)), 3) for mean in means[cause]]
        record = {"case_id": f"DAY3-{index:05d}", "cohort": "candidate", "bench": "dark-current",
                  "base": "coated_cloth" if index % 2 else "leather", "crease_no": 1 + index % 7,
                  "dark_dots": dark, "seam_halo": seam, "board_halo": board,
                  "pressure_pct": None, "ambient_lux": None, "bellows_depth_cm": None,
                  "tear_mm": round(rng.uniform(.5, 6.0), 2), "confirmed_cause": None}
        if index % 24 == 0:
            record["seam_halo"] = None
        if index % 100 == 0:
            record["base"] = "rubberized_silk"
        result.append(record)
    return result


if __name__ == "__main__":
    initialize()
    print(json.dumps(seed()))
