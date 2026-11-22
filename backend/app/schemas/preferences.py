from typing import Annotated, Literal

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints


def normalize_category(value: object) -> object:
    if isinstance(value, str):
        return "-".join(value.strip().lower().replace("_", " ").replace("-", " ").split())
    return value


def normalize_work_mode(value: object) -> object:
    normalized = normalize_category(value)
    return "onsite" if normalized == "on-site" else normalized


WorkMode = Annotated[
    Literal["remote", "hybrid", "onsite"], BeforeValidator(normalize_work_mode)
]
EmploymentType = Annotated[
    Literal["internship", "full-time", "contract"], BeforeValidator(normalize_category)
]
ShortText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250, pattern=r"^[^\x00]+$")
]
SkillName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00]+$")
]

SKILL_ALIASES = {
    "amazon web services": "aws",
    "google cloud platform": "gcp",
    "js": "javascript",
    "k8s": "kubernetes",
    "nodejs": "node.js",
    "postgres": "postgresql",
    "react.js": "react",
    "reactjs": "react",
    "scikit learn": "scikit-learn",
    "ts": "typescript",
}


def normalize_skills(skills: list[str]) -> list[str]:
    names = {" ".join(skill.casefold().split()) for skill in skills}
    return sorted({SKILL_ALIASES.get(name, name) for name in names})


SkillList = Annotated[list[SkillName], Field(max_length=100), AfterValidator(normalize_skills)]
