from typing import Any, Dict, Optional, TypedDict
from langgraph.graph import END, START, StateGraph

from app.llm.gemini_client import GeminiClient
from app.schemas import PlanRequest, WorkflowPlan


class PlannerState(TypedDict, total=False):
    request: PlanRequest
    sanitized_metadata: Optional[Dict[str, Any]]
    plan: WorkflowPlan


class PlannerAgent:
    """
    Agent 1: Structured Planner Agent orchestrated via LangGraph.
    Strictly plans tasks without executing any CSV operations or code.
    """

    def __init__(self, gemini_client: Optional[GeminiClient] = None):
        self.gemini_client = gemini_client or GeminiClient()
        self.graph = self._build_graph()

    def _prepare_context(self, state: PlannerState) -> PlannerState:
        req = state["request"]
        meta = req.file_metadata or {}
        # Strip server filesystem paths before passing metadata to LLM prompt
        safe_meta = {
            k: v
            for k, v in meta.items()
            if k in {"originalName", "rowCount", "columnCount", "columns", "size", "mimeType"}
        }
        return {"sanitized_metadata": safe_meta or None}

    def _invoke_gemini(self, state: PlannerState) -> PlannerState:
        req = state["request"]
        plan = self.gemini_client.generate_plan(
            original_request=req.original_request,
            file_metadata=state.get("sanitized_metadata"),
        )
        return {"plan": plan}

    def _validate_plan(self, state: PlannerState) -> PlannerState:
        # Re-run strict Pydantic validation to guarantee authorized tools & DAG integrity
        validated = WorkflowPlan.model_validate(state["plan"].model_dump())
        return {"plan": validated}

    def _build_graph(self):
        builder = StateGraph(PlannerState)
        builder.add_node("prepare_context", self._prepare_context)
        builder.add_node("invoke_gemini", self._invoke_gemini)
        builder.add_node("validate_plan", self._validate_plan)

        builder.add_edge(START, "prepare_context")
        builder.add_edge("prepare_context", "invoke_gemini")
        builder.add_edge("invoke_gemini", "validate_plan")
        builder.add_edge("validate_plan", END)
        return builder.compile()

    def run(self, request: PlanRequest) -> WorkflowPlan:
        result = self.graph.invoke({"request": request})
        return result["plan"]
