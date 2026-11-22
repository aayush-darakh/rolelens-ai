"""Run four opt-in OpenAI chat turns against the local app and PostgreSQL."""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from uuid import UUID

from fastapi.testclient import TestClient
from httpx import Response
from pydantic import TypeAdapter, ValidationError
from pydantic_settings import SettingsError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agent.config import AgentSettings, get_agent_settings
from app.db.session import get_engine
from app.main import app
from app.models import Job
from app.schemas.agent import AgentChatResponse, ConversationHistory, ConversationMessage, ToolName
from app.schemas.job import SYNTHETIC_SOURCE
from app.schemas.profile import PreferenceEventRead, ProfileCreate, ProfileRead
from app.search import semantic
from app.search.embeddings import EmbeddingError

DEMO_PROFILE = ProfileCreate(
    preferred_roles=["AI Engineer", "Python Backend Engineer"],
    candidate_skills=["Python", "FastAPI", "PostgreSQL", "LangGraph", "RAG"],
    location_preferences=[],
    work_mode_preferences=[],
    constraints={"rolelens_live_demo": True, "hard_constraints": {"employment_types": ["internship"]}},
).model_dump(exclude_unset=True)

PROMPT_A = "Can you tell me my current skills and job preferences?"
PROMPT_B = "Find Python backend internships matching my skills."
PROMPT_C = "From now on, I only want remote internships. Save this preference."
PROMPT_D = "Find opportunities based on my updated preferences."
EVENTS = TypeAdapter(list[PreferenceEventRead])


class SmokeFailure(RuntimeError):
    """A verification failure with a message safe to display."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeFailure(message)


def successful(response: Response, operation: str) -> str:
    require(response.status_code == 200, f"{operation} returned HTTP {response.status_code}.")
    return response.text


def verify_demo(profile: ProfileRead) -> None:
    actual = profile.model_dump(include=set(DEMO_PROFILE))
    hard = actual["constraints"].get("hard_constraints")
    if isinstance(hard, dict) and hard.get("work_modes") in ([], ["remote"]):
        hard.pop("work_modes")
    require(actual == DEMO_PROFILE, "The configured profile does not match the fictional smoke-test profile.")


def chat_turn(
    client: TestClient,
    scenario: str,
    profile_id: UUID,
    prompt: str,
    expected_tool: ToolName,
    conversation_id: UUID | None = None,
) -> AgentChatResponse:
    body = {"profile_id": str(profile_id), "message": prompt}
    if conversation_id is not None:
        body["conversation_id"] = str(conversation_id)
    response = client.post("/api/agent/chat", json=body)
    if response.status_code not in {200, 409, 503}:
        raise SmokeFailure(f"{scenario} returned HTTP {response.status_code}.")
    result = AgentChatResponse.model_validate_json(response.content)
    tools = ", ".join(result.tools_invoked) or "none"
    print(f"{scenario} tools invoked: {tools}")
    if result.error is not None:
        raise SmokeFailure(f"{scenario} returned HTTP {response.status_code} ({result.error.code}).")
    require(response.status_code == 200, f"{scenario} returned HTTP {response.status_code}.")
    require(result.tools_invoked == [expected_tool], f"{scenario} did not invoke the expected tool once.")
    require(result.conversation_id is not None and (
        conversation_id is None or result.conversation_id == conversation_id
    ), f"{scenario} returned a missing or different conversation ID.")
    return result


def verify_profile_reply(result: AgentChatResponse, profile: ProfileRead, *, saved: bool) -> None:
    require(result.profile == profile and not result.recommendations and result.match_explanation is None,
            "The structured profile disagrees with PostgreSQL.")
    heading = "Your preference request was saved." if saved else "Here are your saved preferences."
    expected = [
        heading,
        f"Preferred roles include {', '.join(profile.preferred_roles)}.",
        f"Technical skills include {', '.join(profile.candidate_skills)}.",
        "Preferred locations include none listed.",
        "Preferred work modes include none listed.",
        "Employment preferences are none listed.",
    ]
    lines = result.assistant_response.splitlines()
    prefix = "Saved hard constraints are "
    require(lines[:-1] == expected and lines[-1].startswith(prefix) and lines[-1].endswith("."),
            "The displayed profile disagrees with PostgreSQL.")
    try:
        hard = json.loads(lines[-1][len(prefix):-1])
    except json.JSONDecodeError:
        raise SmokeFailure("The displayed hard constraints could not be read.") from None
    require(hard == profile.constraints["hard_constraints"], "The displayed constraints disagree with PostgreSQL.")


def verify_search(result: AgentChatResponse, *, remote_only: bool) -> None:
    require(bool(result.recommendations), "Search returned zero jobs in the seeded catalog.")
    require(result.profile is None and result.match_explanation is None, "Search returned unrelated tool data.")
    ids = [recommendation.job_id for recommendation in result.recommendations]
    with Session(get_engine()) as db:
        jobs = db.execute(select(
            Job.id, Job.title, Job.company, Job.location, Job.work_mode, Job.employment_type, Job.is_active, Job.source
        ).where(Job.id.in_(ids))).all()
    by_id = {job.id: job for job in jobs}
    require(len(by_id) == len(ids), "Search returned a duplicate or nonexistent job.")
    lines = []
    for rank, hit in enumerate(result.recommendations, 1):
        job = by_id[hit.job_id]
        require(job.is_active and job.employment_type == "internship", "Search violated the internship or active filter.")
        require(not remote_only or job.work_mode == "remote", "Search violated the remote-only restriction.")
        require((hit.rank, hit.title, hit.company, hit.location, hit.work_mode, hit.employment_type, hit.is_synthetic) == (
            rank, job.title, job.company, job.location, job.work_mode, job.employment_type, job.source == SYNTHETIC_SOURCE
        ), "A structured recommendation disagrees with PostgreSQL.")
        lines.append(f"{rank}. {job.title} at {job.company}")
    label = "listing" if len(ids) == 1 else "listings"
    require(result.assistant_response.splitlines() == [f"I found {len(ids)} eligible {label}.", *lines],
            "The search answer disagrees with the structured recommendations.")


def run_checks(profile_id: UUID) -> None:
    profile_path = f"/api/profiles/{profile_id}"
    transcript: list[ConversationMessage] = []

    with TestClient(app, raise_server_exceptions=False) as first:
        baseline = ProfileRead.model_validate_json(successful(first.get(profile_path), "Read demo profile"))
        verify_demo(baseline)
        try:
            semantic.encode_search_query("Python backend internships")
        except EmbeddingError:
            raise SmokeFailure("The local embedding model is unavailable. Check the model cache before retrying.") from None
        if baseline.constraints["hard_constraints"].get("work_modes") == ["remote"]:
            baseline = ProfileRead.model_validate_json(successful(first.patch(profile_path, json={
                "constraints": {"hard_constraints": {"work_modes": []}}
            }), "Reset demo work-mode preference"))
            verify_demo(baseline)
            require(baseline.constraints["hard_constraints"]["work_modes"] == [], "Could not reset the demo profile.")
            print("Cleared the demo's previous remote-only setting to test a fresh change.")
        before = EVENTS.validate_json(successful(first.get(f"{profile_path}/history"), "Read baseline events"))

        a = chat_turn(first, "A", profile_id, PROMPT_A, "get_profile")
        verify_profile_reply(a, baseline, saved=False)
        conversation_id = a.conversation_id
        if conversation_id is None:
            raise SmokeFailure("A did not start a conversation.")
        print("A passed. Profile and display skills matched PostgreSQL.")

        b = chat_turn(first, "B", profile_id, PROMPT_B, "search_jobs", conversation_id)
        verify_search(b, remote_only=False)
        print(f"B passed. Verified {len(b.recommendations)} internship recommendations in PostgreSQL.")

        c = chat_turn(first, "C", profile_id, PROMPT_C, "update_preferences", conversation_id)
        saved = ProfileRead.model_validate_json(successful(first.get(profile_path), "Verify committed profile"))
        verify_demo(saved)
        require(saved.constraints["hard_constraints"].get("work_modes") == ["remote"],
                "C did not save a remote-only preference.")
        verify_profile_reply(c, saved, saved=True)
        events = EVENTS.validate_json(successful(first.get(f"{profile_path}/history"), "Read committed events"))
        require(len(events) == len(before) + 1 and events[:-1] == before,
                "C did not create exactly one preference event across the first three turns.")
        event = events[-1]
        require(event.user_profile_id == profile_id and event.changed_field == "constraints"
                and event.previous_value == baseline.constraints and event.new_value == saved.constraints,
                "C preference history disagrees with the profile change.")
        print("C passed. Confirmed the committed remote-only preference and its single audit event.")

        for prompt, answer in ((PROMPT_A, a), (PROMPT_B, b), (PROMPT_C, c)):
            transcript.extend((ConversationMessage(role="user", content=prompt),
                               ConversationMessage(role="assistant", content=answer.assistant_response)))

    history_path = f"/api/agent/conversations/{conversation_id}/messages?profile_id={profile_id}"
    with TestClient(app, raise_server_exceptions=False) as restarted:
        restored = ConversationHistory.model_validate_json(successful(restarted.get(history_path), "Restore transcript"))
        require(restored.conversation_id == conversation_id and restored.messages == transcript,
                "D did not restore all earlier turns after restarting the app resources.")
        d = chat_turn(restarted, "D", profile_id, PROMPT_D, "search_jobs", conversation_id)
        verify_search(d, remote_only=True)
        transcript.extend((ConversationMessage(role="user", content=PROMPT_D),
                           ConversationMessage(role="assistant", content=d.assistant_response)))
        final = ConversationHistory.model_validate_json(successful(restarted.get(history_path), "Verify transcript"))
        require(final.conversation_id == conversation_id and final.messages == transcript,
                "D did not append exactly one user and assistant turn.")
        final_events = EVENTS.validate_json(successful(restarted.get(f"{profile_path}/history"), "Verify no replay"))
        require(final_events == events, "D created an unexpected preference event.")
        print(f"D passed. Restored the conversation and verified {len(d.recommendations)} remote internships.")


def live_profile(settings: AgentSettings) -> UUID:
    if settings.api_key is None or not settings.api_key.get_secret_value().strip():
        raise SmokeFailure("Set ROLELENS_LLM_API_KEY in the ignored root .env (or set OPENAI_API_KEY).")
    require(bool(settings.model and settings.model.strip()), "Set ROLELENS_AGENT_MODEL in the ignored root .env.")
    require(settings.base_url is None or str(settings.base_url).rstrip("/") == "https://api.openai.com/v1",
            "The live smoke uses the official OpenAI endpoint. Clear the custom provider base URL.")
    if settings.demo_profile_id is None:
        raise SmokeFailure("Set ROLELENS_AGENT_DEMO_PROFILE_ID to the fictional demo profile UUID.")
    return settings.demo_profile_id


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Allow up to four billable OpenAI requests.")
    if not parser.parse_args(argv).live:
        print("Live smoke skipped. Pass --live to allow up to four provider requests.")
        return 0

    os.environ["ROLELENS_AGENT_MAX_TOOL_ROUNDS"] = "1"
    get_agent_settings.cache_clear()
    try:
        run_checks(live_profile(get_agent_settings()))
    except SmokeFailure as exc:
        print(f"Live smoke failed. {exc}", file=sys.stderr)
        return 1
    except (ValidationError, SettingsError):
        print("Live smoke failed. Local configuration or a response had an unexpected format.", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("Live smoke failed. PostgreSQL verification was unavailable.", file=sys.stderr)
        return 1
    print("Live smoke passed. Four tool executions verified with PostgreSQL.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
