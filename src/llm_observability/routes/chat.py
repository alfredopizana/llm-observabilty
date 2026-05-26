"""POST /chat -- main agent entrypoint."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..agent.factory import run_agent
from ..context import get_correlation_id, get_request_context
from ..logging_config import get_logger
from ..pii import detect, mask

router = APIRouter()
log = get_logger(__name__)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    correlation_id: str
    answer: str
    answer_masked: str
    tool_calls: int
    pii_in_input: dict[str, int]
    pii_in_output: dict[str, int]


@router.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest) -> ChatResponse:
    ctx = get_request_context()
    correlation_id = ctx.get("correlation_id", "unknown")

    pii_input = detect(payload.message)
    log.info(
        "chat.received",
        message_chars=len(payload.message),
        pii_in_input=pii_input.counts_dict(),
    )

    # Metadata that LangSmith will index against every run/sub-run for this call.
    metadata = {
        "correlation_id": correlation_id,
        "user_id": ctx.get("user_id"),
        "role": ctx.get("role"),
        "pii_in_input_total": pii_input.total,
    }

    result = run_agent(payload.message, metadata=metadata)

    answer = str(result.get("output", ""))
    pii_output = detect(answer)
    tool_calls = len(result.get("intermediate_steps", []) or [])

    log.info(
        "chat.completed",
        tool_calls=tool_calls,
        answer_chars=len(answer),
        pii_in_output=pii_output.counts_dict(),
    )

    return ChatResponse(
        correlation_id=correlation_id,
        answer=answer,
        answer_masked=mask(answer, pii_output),
        tool_calls=tool_calls,
        pii_in_input=pii_input.counts_dict(),
        pii_in_output=pii_output.counts_dict(),
    )
