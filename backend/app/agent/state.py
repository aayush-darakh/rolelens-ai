from dataclasses import dataclass, field

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.graph import MessagesState

from app.agent.tools import ToolResult
from app.schemas.agent import AgentChatResponse, AgentError, ToolName


class AgentState(MessagesState):
    turn_complete: bool


@dataclass
class AgentTurn:
    """Current request state kept in LangGraph runtime context, outside checkpoints."""

    tool_rounds: int = 0
    tools_invoked: list[ToolName] = field(default_factory=list)
    planning: list[AIMessage | ToolMessage] = field(default_factory=list)
    result: ToolResult | None = None
    error: AgentError | None = None
    reply: AgentChatResponse | None = None
