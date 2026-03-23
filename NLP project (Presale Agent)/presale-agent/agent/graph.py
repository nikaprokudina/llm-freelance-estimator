from langgraph.graph import StateGraph, END
from agent.schemas import GraphState, AgentOutput
from agent.llm_client import analyze_text, generate_questions, generate_result


def analyze_node(state: GraphState) -> dict:
    text = state.get("input_text", "")
    clarification = state.get("clarification", "")

    if clarification:
        text += f"\n\nУточнения от пользователя:\n{clarification}"

    analysis = analyze_text(text)

    has_enough = analysis.get("has_enough_data", True)
    grey_zones = analysis.get("grey_zones", [])

    return {
        "analysis": analysis,
        "needs_clarification": not has_enough and len(grey_zones) > 0,
    }


def clarify_node(state: GraphState) -> dict:
    analysis = state.get("analysis", {})
    grey_zones = analysis.get("grey_zones", [])
    questions = generate_questions(grey_zones)
    return {"questions": questions}


def generate_node(state: GraphState) -> dict:
    analysis = state.get("analysis", {})
    clarification = state.get("clarification", "")

    result = generate_result(
        requirements=analysis.get("requirements", []),
        constraints=analysis.get("constraints", {}),
        context=clarification,
    )

    return {
        "generation": {
            "requirements": analysis.get("requirements", []),
            "grey_zones": analysis.get("grey_zones", []),
            "risks": result.get("risks", []),
            "wbs": result.get("wbs", []),
            "total_days": result.get("total_days", 0),
            "total_cost_rub": result.get("total_cost_rub", 0),
            "proposal_md": result.get("proposal_md", ""),
        }
    }


def route_after_analysis(state: GraphState) -> str:
    if state.get("clarification"):
        return "generate"
    if state.get("needs_clarification"):
        return "clarify"
    return "generate"


def build_graph():
    graph = StateGraph(GraphState)

    graph.add_node("analyze", analyze_node)
    graph.add_node("clarify", clarify_node)
    graph.add_node("generate", generate_node)

    graph.set_entry_point("analyze")

    graph.add_conditional_edges(
        "analyze",
        route_after_analysis,
        {"clarify": "clarify", "generate": "generate"},
    )
    graph.add_edge("clarify", END)
    graph.add_edge("generate", END)

    return graph.compile()


agent_graph = build_graph()


def run_agent(session_id: str, payload: dict) -> dict:
    initial_state: GraphState = {
        "input_text": payload.get("text", ""),
        "clarification": payload.get("clarification", ""),
        "analysis": {},
        "questions": [],
        "generation": {},
        "needs_clarification": False,
        "error": "",
    }

    try:
        final_state = agent_graph.invoke(initial_state)
    except Exception as e:
        return AgentOutput(
            state="error",
            error=f"Ошибка агента: {str(e)}"
        ).model_dump()

    questions = final_state.get("questions", [])
    if questions and not payload.get("clarification"):
        return AgentOutput(
            state="questions",
            questions=questions,
        ).model_dump()

    generation = final_state.get("generation", {})
    if generation:
        return AgentOutput(
            state="result",
            result=generation,
        ).model_dump()

    return AgentOutput(
        state="error",
        error="Агент не смог обработать запрос"
    ).model_dump()