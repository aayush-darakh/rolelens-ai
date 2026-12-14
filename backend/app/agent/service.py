from collections.abc import Sequence
from dataclasses import replace

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from langchain_openai import ChatOpenAI
from langsmith import tracing_context
from psycopg import Error

from app.agent.checkpoint import ConversationCheckpoint
from app.agent.config import GROQ_BASE_URL, AgentSettings
from app.agent.graph import build_graph
from app.agent.history import ConversationIncomplete, prior_job_references
from app.agent.responses import error_response
from app.agent.state import AgentTurn
from app.agent.tools import ToolContext, build_tools
from app.schemas.agent import AgentChatResponse


def get_chat_model(settings: AgentSettings) -> BaseChatModel | None:
    key = settings.api_key.get_secret_value().strip() if settings.api_key else ""
    model = settings.selected_model
    if not key or not model:
        return None
    groq_options = {"max_tokens": 700, "reasoning_effort": "low"} if (
        settings.endpoint == GROQ_BASE_URL and model.startswith("openai/gpt-oss-")
    ) else {}
    return ChatOpenAI(
        model=model,
        api_key=key,
        base_url=settings.endpoint,
        timeout=12,
        max_retries=0,
        use_responses_api=False,
        **groq_options,
    )


def run_agent(
    context: ToolContext,
    settings: AgentSettings,
    thread: ConversationCheckpoint,
    history: Sequence[BaseMessage],
) -> AgentChatResponse:
    turn = AgentTurn()
    with tracing_context(enabled=False):
        try:
            model = get_chat_model(settings)
            if model is None:
                return error_response(
                    "agent_not_configured", "Configure an LLM API key and a tool-capable model."
                )
            context = replace(context, prior_job_ids=prior_job_references(history))
            personal = context.account_id is not None
            rounds = 1 if personal else settings.max_tool_rounds
            graph = build_graph(
                model,
                build_tools(context),
                max_tool_rounds=rounds,
                checkpointer=thread.saver,
                compact=personal,
            )
        except Exception:
            return error_response("model_unavailable", "The agent could not initialize the chat model.")
        try:
            graph.invoke(
                {"messages": [HumanMessage(content=context.message)], "turn_complete": False},
                config={**thread.config, "recursion_limit": 2 * rounds + 4},
                context=turn,
                durability="exit" if personal else "sync",
            )
        except Error:
            raise
        except Exception:
            raise ConversationIncomplete from None
    if turn.reply is None:
        raise ConversationIncomplete
    return turn.reply.model_copy(update={"conversation_id": thread.conversation_id})
