from fastapi import APIRouter, Depends, HTTPException, Query

from src.business.profile import PROFILE
from src.contracts import ReviewInput
from src.exports import plan_archive
from src.reviews import decide, read_review
from src.runs_api import require_run
from src.security import identity, require_role
from src.settings import JWT_ISSUER
from src.storage import engine

router = APIRouter(prefix="/api/plans")


@router.get("/{run_id}")
def plan(run_id: str, actor=Depends(identity)):
    with engine.connect() as conn:
        run = require_run(conn, run_id, succeeded=True)
        review = read_review(conn, run_id)
    return {"run_id": run_id, "project": PROFILE["title"], "review": review,
            "items": run["result"]["items"]}


@router.post("/{run_id}/review", status_code=201)
def review_plan(run_id: str, payload: ReviewInput, actor=Depends(require_role("reviewer"))):
    with engine.begin() as conn:
        require_run(conn, run_id, succeeded=True)
        review = decide(conn, run_id, actor["email"], payload.decision, payload.note)
        if review is None:
            raise HTTPException(409, "The plan already has a recorded decision; submit a new run")
    return review


@router.get("/{run_id}/export")
def export_plan(run_id: str, sheet: str = Query("handoff", pattern=r"^(all|handoff|manual_review|remeasure)$"),
                actor=Depends(identity)):
    with engine.connect() as conn:
        run = require_run(conn, run_id, succeeded=True)
        review = read_review(conn, run_id)
    if review is None or review["decision"] != "approved":
        raise HTTPException(409, "Approval is required before handoff")
    if sheet == "all":
        return plan_archive(run["result"], f"{JWT_ISSUER}-{run_id[:8]}.zip", "all")
    return plan_archive(run["result"], f"{JWT_ISSUER}-{run_id[:8]}-{sheet}.csv", sheet)


@router.get("/{run_id}/handoff")
def handoff_sheet(run_id: str, actor=Depends(identity)):
    """The handoff list alone, for the station lead who only starts cameras."""
    with engine.connect() as conn:
        run = require_run(conn, run_id, succeeded=True)
        review = read_review(conn, run_id)
    if review is None or review["decision"] != "approved":
        raise HTTPException(409, "Approval is required before handoff")
    return plan_archive(run["result"], f"{JWT_ISSUER}-{run_id[:8]}-handoff.csv", "handoff")
