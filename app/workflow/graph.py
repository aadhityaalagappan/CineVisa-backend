
"""Build the CineVisa LangGraph workflow."""

from langgraph.graph import (
    StateGraph,
    START,
    END,
)

from app.workflow.state import CineVisaState

from app.workflow.nodes import (
    load_profile_node,
    taste_node,
    intent_node,
    retrieval_node,
    discovery_node,
    similarity_node,
    feedback_node,
    response_node,
    missing_profile_node,
)


def route_action(state: CineVisaState):
    """
    Decide which branch to execute based on
    the requested action and saved profile.
    """
    if state.get("status") == "error":
        return "respond"

    action = state.get("action", "recommend")

    if action == "taste":
        return "taste"

    if state.get("taste") is None:
        return "missing_profile"

    if action == "feedback":
        return "feedback"

    return "intent"


def route_after_intent(state: CineVisaState):
    if state.get("status") == "error":
        return "respond"

    # Clarify only when the Intent Agent explicitly
    # reports that clarification is required.
    intent = state.get("intent")

    questions = getattr(
        intent,
        "clarifying_questions",
        [],
    ) or []

    if questions:
        return "clarify"

    return "retrieve"


def route_after_retrieval(state: CineVisaState):
    if state.get("status") == "error":
        return "respond"

    if not state.get("retrieved"):
        return "respond"

    return "discover"


def route_after_discovery(state: CineVisaState):
    if state.get("status") == "error":
        return "respond"

    if not state.get("candidates"):
        return "respond"

    return "similarity"


def clarification_node(state: CineVisaState):
    intent = state["intent"]

    questions = getattr(
        intent,
        "clarifying_questions",
        [],
    ) or []

    return {
        "status": "needs_clarification",
        "response": questions[0] if questions else (
            "Could you clarify what you'd like to watch?"
        ),
        "trace": [
            "Clarification requested",
        ],
    }


def build_workflow():
    graph = StateGraph(CineVisaState)

    # Register nodes.
    graph.add_node(
        "load_profile",
        load_profile_node,
    )

    graph.add_node(
        "taste",
        taste_node,
    )

    graph.add_node(
        "intent",
        intent_node,
    )

    graph.add_node(
        "retrieve",
        retrieval_node,
    )

    graph.add_node(
        "discover",
        discovery_node,
    )

    graph.add_node(
        "similarity",
        similarity_node,
    )

    graph.add_node(
        "feedback",
        feedback_node,
    )

    graph.add_node(
        "missing_profile",
        missing_profile_node,
    )

    graph.add_node(
        "clarify",
        clarification_node,
    )

    graph.add_node(
        "respond",
        response_node,
    )

    # Every request first loads persistent memory.
    graph.add_edge(START, "load_profile")

    # Route by requested action and profile state.
    graph.add_conditional_edges(
        "load_profile",
        route_action,
        {
            "taste": "taste",
            "feedback": "feedback",
            "intent": "intent",
            "missing_profile": "missing_profile",
            "respond": "respond",
        },
    )

    graph.add_edge("taste", "respond")
    graph.add_edge("feedback", "respond")
    graph.add_edge("missing_profile", "respond")

    # Recommendation branch.
    graph.add_conditional_edges(
        "intent",
        route_after_intent,
        {
            "retrieve": "retrieve",
            "clarify": "clarify",
            "respond": "respond",
        },
    )

    graph.add_edge("clarify", "respond")

    graph.add_conditional_edges(
        "retrieve",
        route_after_retrieval,
        {
            "discover": "discover",
            "respond": "respond",
        },
    )

    graph.add_conditional_edges(
        "discover",
        route_after_discovery,
        {
            "similarity": "similarity",
            "respond": "respond",
        },
    )

    graph.add_edge("similarity", "respond")
    graph.add_edge("respond", END)

    return graph.compile()


cinevisa_graph = build_workflow()
