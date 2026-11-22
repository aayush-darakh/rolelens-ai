import re

from app.schemas.constraints import HARD_CONSTRAINTS_KEY, HardConstraints
from app.schemas.preferences import SKILL_ALIASES, normalize_category, normalize_work_mode
from app.schemas.profile import ProfilePatch

_WORK_MODE = re.compile(r"\b(?:remote|hybrid|on[ -]?site)\b", re.I)
_EMPLOYMENT = re.compile(r"\b(?:internships?|full[ -]time|contracts?)\b", re.I)
_EDIT = re.compile(
    r"^(?:(?:please|can you|could you)\s+)*(set|change|update|replace|clear)\s+my\b",
    re.I,
)
_EXPLICIT_SAVE = re.compile(
    r"from now on,? i only want "
    r"(?P<target>(?:remote|hybrid|on[ -]?site) (?:internships?|full[ -]time|contracts?))"
    r"[.!]? save this preference[.!]?"
)
_AMBIGUOUS = re.compile(r"\b(?:not|unless|if|except|excluding|from|don't|never)\b", re.I)
_MANDATORY = re.compile(
    r"\b(?:only|hard|mandatory|strict|requires?|required|must|restrict|allowed)\b", re.I
)
_SCOPES = {
    "preferred_roles": re.compile(r"\b(?:roles?|titles?)\b", re.I),
    "candidate_skills": re.compile(r"\bskills?\b", re.I),
    "locations": re.compile(r"\b(?:locations?|cities|city)\b", re.I),
    "work_modes": re.compile(r"\b(?:work|work[_ -]?modes?|remote|hybrid|on[ -]?site)\b", re.I),
    "employment_types": re.compile(r"\b(?:employment|internships?|full[ -]time|contracts?)\b", re.I),
}


def search_policy(message: str) -> HardConstraints:
    """Recognize simple work-mode and employment terms without editing the profile."""
    modes = dict.fromkeys(normalize_work_mode(match) for match in _WORK_MODE.findall(message))
    types = dict.fromkeys(
        normalize_category(match.casefold().rstrip("s")) for match in _EMPLOYMENT.findall(message)
    )
    return HardConstraints.model_validate({"work_modes": list(modes), "employment_types": list(types)})


def ambiguous_categories(message: str, policy: HardConstraints) -> bool:
    return bool((policy.work_modes or policy.employment_types) and _AMBIGUOUS.search(message))


def _literal_value_present(value: str, message: str, *, skill: bool) -> bool:
    labels = [value]
    if skill:
        labels.extend(alias for alias, canonical in SKILL_ALIASES.items() if canonical == value)
    return any(re.search(rf"(?<!\w){re.escape(label.casefold())}(?!\w)", message) for label in labels)


def authorizes_patch(message: str, patch: ProfilePatch) -> bool:
    """Require the original message to name each edited field and its target values."""
    message = " ".join(message.casefold().split())
    explicit_save = _EXPLICIT_SAVE.fullmatch(message)
    if explicit_save:
        message = f"set my hard work mode and employment restrictions to {explicit_save['target']}"
    edit = _EDIT.match(message)
    if edit is None or _AMBIGUOUS.search(message):
        return False
    clear = edit.group(1) == "clear"
    scope, separator, targets = message[edit.end():].partition(" to ")
    if not clear and (not separator or re.search(r"[.!?;]\s+\w", targets)):
        return False
    mandatory = bool(_MANDATORY.search(message))
    categories = search_policy(targets)
    fields = patch.model_dump(exclude_unset=True)
    constraints = fields.pop("constraints", {})
    hard = constraints.pop(HARD_CONSTRAINTS_KEY, {})
    if set(constraints) - {"employment_types"} or not (fields or constraints or hard):
        return False

    edits = [
        ({"location_preferences": "locations", "work_mode_preferences": "work_modes"}.get(key, key),
         values, False)
        for key, values in (fields | constraints).items()
    ]
    edits.extend((key, values, True) for key, values in hard.items())
    for name, values, is_hard in edits:
        if not _SCOPES[name].search(scope):
            return False
        if name in {"work_modes", "locations", "employment_types"} and is_hard != mandatory:
            return False
        if clear:
            if values:
                return False
        elif not values:
            return False
        elif name in {"work_modes", "employment_types"}:
            if set(values) != set(getattr(categories, name)):
                return False
        elif not all(_literal_value_present(value, targets, skill=name == "candidate_skills") for value in values):
            return False
    return True
