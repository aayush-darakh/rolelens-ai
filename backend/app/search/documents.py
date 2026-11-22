from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models import Job

_DOCUMENT_SECTIONS = (
    ("title", "Title"),
    ("required_skills", "Required skills"),
    ("preferred_skills", "Preferred skills"),
    ("description", "Description"),
)
JOB_DOCUMENT_FIELDS = tuple(field for field, _ in _DOCUMENT_SECTIONS)


def build_job_document(job: Job) -> str:
    sections = []
    for field, heading in _DOCUMENT_SECTIONS:
        value = getattr(job, field)
        if isinstance(value, list):
            value = ", ".join(value)
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{field} must contain text")
        if value and value.strip():
            sections.append(f"{heading}: {value.strip()}")
    if not sections:
        raise ValueError("job has no searchable content")
    return "\n".join(sections)
