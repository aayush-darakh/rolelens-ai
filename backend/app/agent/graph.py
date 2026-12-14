from typing import Literal, cast
from uuid import uuid4

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from openai import APITimeoutError, AuthenticationError, PermissionDeniedError, RateLimitError
from pydantic import ValidationError

from app.agent.history import JOB_REFERENCE_KEY, model_messages
from app.agent.prompts import SYSTEM_PROMPT
from app.agent.responses import render_reply
from app.agent.state import AgentState, AgentTurn
from app.agent.tools import ToolRejected
from app.schemas.agent import AgentError, ToolName
from app.schemas.constraints import InvalidHardConstraints


def build_graph(
    model: BaseChatModel,
    tools: dict[ToolName, StructuredTool],
    *,
    max_tool_rounds: int,
    checkpointer: BaseCheckpointSaver | None = None,
    system_prompt: str = SYSTEM_PROMPT,
    compact: bool = False,
) -> CompiledStateGraph:
    planner = model.bind_tools(list(tools.values()))

    def plan(state: AgentState, runtime: Runtime[AgentTurn]) -> dict:
        turn = runtime.context
        try:
            reply = planner.invoke([
                SystemMessage(content=system_prompt),
                *model_messages(state["messages"], compact=compact),
                *turn.planning,
            ])
            if not isinstance(reply, AIMessage):
                raise TypeError("Expected a chat-model response")
        except Exception as exc:
            if isinstance(exc, (AuthenticationError, PermissionDeniedError)):
                turn.error = AgentError(
                    code="model_authentication_failed",
                    message="The provider rejected access. Check the local API key and project permissions.",
                )
            elif isinstance(exc, RateLimitError):
                turn.error = AgentError(
                    code="model_rate_limited",
                    message="The AI provider is at its rate or quota limit. Try again later or use Guided Mode.",
                )
            elif isinstance(exc, APITimeoutError):
                turn.error = AgentError(code="model_unavailable", message="The AI provider timed out. Try again or use Guided Mode.")
            else:
                turn.error = AgentError(
                    code="model_unavailable",
                    message="The chat model is unavailable. Check the local provider configuration.",
                )
            return {"turn_complete": False}
        if len(reply.tool_calls) != 1 or reply.invalid_tool_calls or not reply.tool_calls[0].get("id"):
            turn.error = AgentError(
                code="clarification_required",
                message=(
                    "Please ask for one action: search jobs, show preferences, save an explicit "
                    "preference change, or explain a job by UUID."
                ),
            )
        else:
            turn.planning.append(reply)
            turn.error = None
        return {"turn_complete": False}

    def after_plan(_state: AgentState, runtime: Runtime[AgentTurn]) -> Literal["tools", "respond"]:
        return "respond" if runtime.context.error is not None else "tools"

    def execute_tool(_state: AgentState, runtime: Runtime[AgentTurn]) -> dict:
        turn = runtime.context
        message = cast(AIMessage, turn.planning[-1])
        call = message.tool_calls[0]
        name = cast(ToolName, call["name"])
        tool = tools.get(name)
        turn.tool_rounds += 1
        try:
            if tool is None:
                raise ToolRejected("invalid_tool_arguments", "Select one of the registered tools.")
            # Validate before dispatch, including the empty get_profile schema.
            arguments = tool.args_schema.model_validate(call["args"])
        except (ToolRejected, ValidationError):
            turn.error = AgentError(
                code="invalid_tool_arguments",
                message="Use one registered tool with only its declared arguments.",
            )
            if turn.tool_rounds >= max_tool_rounds:
                turn.error = AgentError(
                    code="tool_limit_reached",
                    message="I reached the tool-call limit. Please rephrase your request.",
                )
            turn.planning.append(ToolMessage(content=turn.error.message, tool_call_id=call["id"]))
            return {"turn_complete": False}

        turn.tools_invoked.append(name)
        try:
            # Preserve omitted PATCH fields instead of expanding schema defaults into a write.
            supplied = {field: getattr(arguments, field) for field in arguments.model_fields_set}
            turn.result = tool.func(**supplied)
        except ToolRejected as exc:
            turn.error = exc.error
        except InvalidHardConstraints:
            turn.error = AgentError(
                code="preference_conflict", message="The hard preferences are invalid or conflicting."
            )
        except Exception:
            turn.error = AgentError(code="tool_unavailable", message="The requested tool could not complete.")
        return {"turn_complete": False}

    def after_tool(_state: AgentState, runtime: Runtime[AgentTurn]) -> Literal["agent", "respond"]:
        error = runtime.context.error
        if error is not None and error.code == "invalid_tool_arguments":
            return "agent"
        return "respond"

    def respond(_state: AgentState, runtime: Runtime[AgentTurn]) -> dict:
        turn = runtime.context
        reply = render_reply(turn)
        turn.reply = reply
        messages = [
            ToolMessage(
                name=name,
                content="Tool completed." if reply.error is None else "Tool did not complete.",
                tool_call_id=str(uuid4()),
            )
            for name in turn.tools_invoked
        ]
        messages.append(AIMessage(
            content=reply.assistant_response[:2500] if compact else reply.assistant_response,
            additional_kwargs={JOB_REFERENCE_KEY: [str(job.job_id) for job in reply.recommendations]},
        ))
        return {"messages": messages, "turn_complete": True}

    graph = StateGraph(AgentState, context_schema=AgentTurn)
    graph.add_node("agent", plan)
    graph.add_node("tools", execute_tool)
    graph.add_node("respond", respond)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", after_plan)
    graph.add_conditional_edges("tools", after_tool)
    graph.add_edge("respond", END)
    return graph.compile(checkpointer=checkpointer)
