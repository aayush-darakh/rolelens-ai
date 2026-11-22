import json

from app.agent.state import AgentTurn
from app.schemas.agent import AgentChatResponse, AgentError, AgentErrorCode
from app.schemas.personalized import JobMatchEvidence, PersonalizedSearchResponse
from app.schemas.profile import ProfileRead


def error_response(code: AgentErrorCode, message: str) -> AgentChatResponse:
    return AgentChatResponse(
        assistant_response=message,
        tools_invoked=[],
        recommendations=[],
        error=AgentError(code=code, message=message),
    )


def _render_profile(profile: ProfileRead, *, saved: bool) -> str:
    heading = "Your preference request was saved." if saved else "Here are your saved preferences."
    hard = profile.constraints.get("hard_constraints")
    hard_rules = {}
    if isinstance(hard, dict):
        hard_rules = {
            key: values
            for key, values in hard.items()
            if key in {"work_modes", "locations", "employment_types"}
            and isinstance(values, list)
            and all(isinstance(value, str) for value in values)
        }
    employment = profile.constraints.get("employment_types")
    employment_labels = employment if isinstance(employment, list) else []
    return "\n".join((
        heading,
        f"Preferred roles include {', '.join(profile.preferred_roles) or 'none listed'}.",
        f"Technical skills include {', '.join(profile.candidate_skills) or 'none listed'}.",
        f"Preferred locations include {', '.join(profile.location_preferences) or 'none listed'}.",
        f"Preferred work modes include {', '.join(profile.work_mode_preferences) or 'none listed'}.",
        f"Employment preferences are {', '.join(item for item in employment_labels if isinstance(item, str)) or 'none listed'}.",
        f"Saved hard constraints are {json.dumps(hard_rules, ensure_ascii=False)}.",
    ))


def render_reply(turn: AgentTurn) -> AgentChatResponse:
    names = turn.tools_invoked
    if turn.error is not None:
        return AgentChatResponse(
            assistant_response=turn.error.message, tools_invoked=names,
            recommendations=[], error=turn.error,
        )
    result = turn.result
    if isinstance(result, PersonalizedSearchResponse):
        text = "No matching jobs were found under the applicable constraints."
        if result.results:
            label = "listing" if result.total_returned == 1 else "listings"
            text = "\n".join((
                f"I found {result.total_returned} eligible {label}.",
                *(f"{hit.rank}. {hit.title} at {hit.company}" for hit in result.results),
            ))
        return AgentChatResponse(
            assistant_response=text, tools_invoked=names, recommendations=result.results
        )
    if isinstance(result, ProfileRead):
        return AgentChatResponse(
            assistant_response=_render_profile(result, saved=names[-1] == "update_preferences"),
            tools_invoked=names,
            recommendations=[],
            profile=result,
        )
    if isinstance(result, JobMatchEvidence):
        status = "It meets the current hard constraints." if result.eligible else (
            "It fails the current hard constraints."
        )
        return AgentChatResponse(
            assistant_response=" ".join((
                f"I checked {result.title} against your saved profile.", status,
                *(reason.message for reason in result.exclusions),
                *result.explanation.reasons,
                "Retrieval rank depends on the original search.",
            )),
            tools_invoked=names,
            recommendations=[],
            match_explanation=result,
        )
    return error_response("clarification_required", "Please clarify which career action you want.")
