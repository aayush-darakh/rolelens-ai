from collections.abc import Sequence
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from psycopg import Error

from app.agent.checkpoint import ConversationCheckpoint
from app.schemas.agent import ConversationMessage

CONTEXT_MESSAGES = 20
CONTEXT_MESSAGE_CHARS = 3000
JOB_REFERENCE_KEY = "rolelens_job_ids"


class ConversationNotFound(LookupError):
    """The profile-scoped checkpoint does not exist."""


class ConversationIncomplete(RuntimeError):
    """The checkpoint is malformed or a previous turn did not finish."""


def completed_messages(thread: ConversationCheckpoint) -> list[BaseMessage]:
    try:
        checkpoint = thread.saver.get(thread.config)
    except Error:
        raise
    except Exception:
        raise ConversationIncomplete from None
    if checkpoint is None:
        raise ConversationNotFound
    if not isinstance(checkpoint, dict):
        raise ConversationIncomplete
    channels = checkpoint.get("channel_values")
    if not isinstance(channels, dict) or channels.get("turn_complete") is not True:
        raise ConversationIncomplete
    messages = channels.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ConversationIncomplete

    waiting = False
    for message in messages:
        if not isinstance(message, (HumanMessage, AIMessage, ToolMessage)):
            raise ConversationIncomplete
        if not isinstance(message.content, str):
            raise ConversationIncomplete
        if isinstance(message, HumanMessage) and not waiting:
            waiting = True
        elif isinstance(message, AIMessage) and waiting and not message.tool_calls:
            waiting = False
        elif not (isinstance(message, ToolMessage) and waiting):
            raise ConversationIncomplete
    if waiting:
        raise ConversationIncomplete
    return messages


def display_messages(messages: Sequence[BaseMessage]) -> list[ConversationMessage]:
    return [
        ConversationMessage(
            role="user" if isinstance(message, HumanMessage) else "assistant",
            content=message.content,
        )
        for message in messages
        if isinstance(message, (HumanMessage, AIMessage))
    ]


def _visible_context(messages: Sequence[BaseMessage]) -> list[HumanMessage | AIMessage]:
    return [
        message for message in messages if isinstance(message, (HumanMessage, AIMessage))
    ][-CONTEXT_MESSAGES:]


def _job_references(message: AIMessage) -> list[UUID]:
    values = message.additional_kwargs.get(JOB_REFERENCE_KEY, [])
    if not isinstance(values, list):
        return []
    references = []
    for value in values[:20]:
        if isinstance(value, str):
            try:
                references.append(UUID(value))
            except ValueError:
                continue
    return references


def prior_job_references(messages: Sequence[BaseMessage]) -> frozenset[UUID]:
    return frozenset(
        job_id
        for message in _visible_context(messages)
        if isinstance(message, AIMessage)
        for job_id in _job_references(message)
    )


def model_messages(messages: Sequence[BaseMessage], *, compact: bool = False) -> list[HumanMessage | AIMessage]:
    context = []
    visible = _visible_context(messages)
    for message in visible[-5:] if compact else visible:
        content = message.content[:500 if compact else CONTEXT_MESSAGE_CHARS]
        if isinstance(message, HumanMessage):
            context.append(HumanMessage(content=content))
        else:
            references = _job_references(message)[:5 if compact else 20]
            if references:
                content += "\nPrior recommendation UUIDs in display order are " + ", ".join(map(str, references))
            context.append(AIMessage(content=content))
    return context
