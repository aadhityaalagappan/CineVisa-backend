
from typing import Any, Literal, TypedDict, Annotated
import operator


Action = Literal["taste", "recommend", "feedback"]


class CineVisaState(TypedDict, total=False):
    # Incoming request
    user_id: str
    session_id: str
    message: str
    action: Action

    # Persistent and conversational context
    taste: Any
    session_context: list[dict[str, str]]

    # Agent outputs
    intent: Any
    catalog: list[Any]
    retrieved: list[Any]
    discovery: Any
    candidates: list[Any]
    ranked: Any
    feedback_result: Any

    # Response
    recommendations: list[dict[str, Any]]
    response: str
    status: str
    error: str | None

    # Observability
    trace: Annotated[list[str], operator.add]
