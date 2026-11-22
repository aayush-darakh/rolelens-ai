from fastapi import APIRouter, HTTPException, Response
from pydantic import ValidationError

from app.schemas.evaluation import EvaluationReport
from evals.report import DEFAULT_REPORT_PATH, read_report

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.get("/report", response_model=EvaluationReport)
def latest_report(response: Response) -> EvaluationReport:
    try:
        report = read_report(DEFAULT_REPORT_PATH)
    except FileNotFoundError:
        raise HTTPException(404, detail={"code": "report_missing", "message": "No benchmark report has been generated."}) from None
    except (OSError, ValidationError, ValueError):
        raise HTTPException(503, detail={"code": "report_invalid", "message": "The benchmark report is unavailable or invalid."}) from None
    response.headers["Cache-Control"] = "no-store"
    return report
