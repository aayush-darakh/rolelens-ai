import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.schemas.evaluation import EvaluationReport

BENCHMARK_DIRECTORY = Path(__file__).resolve().parent
DEFAULT_FIXTURE_PATH = BENCHMARK_DIRECTORY / "relevance.json"
DEFAULT_REPORT_PATH = BENCHMARK_DIRECTORY / "reports" / "latest.json"


def read_report(path: Path) -> EvaluationReport:
    with path.open("rb") as stream:
        data = stream.read(2_000_000 + 1)
    if len(data) > 2_000_000:
        raise ValueError("Report exceeds the supported size")
    return EvaluationReport.model_validate_json(data)


def write_report(path: Path, report: EvaluationReport) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(report.model_dump_json(indent=2) + "\n")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
