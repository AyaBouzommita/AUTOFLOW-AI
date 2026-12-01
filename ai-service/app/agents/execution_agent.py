import math
import time
from typing import Any, Dict, List, Optional, TypedDict
import pandas as pd
from langgraph.graph import END, START, StateGraph

from app.config import Settings, get_settings
from app.llm.gemini_client import GeminiClient
from app.schemas import (
    ErrorDetailsSchema,
    ExecuteRequest,
    ExecuteResponse,
    FinalReportSchema,
    TaskItem,
    TaskResultSchema,
    ValidationCheckSchema,
    ValidationResultsSchema,
)
from app.security import validate_csv_path, verify_approved_plan
from app.tools.csv_tools import TOOL_REGISTRY, load_csv_dataframe, run_report_generation


class ExecutionState(TypedDict, total=False):
    request: ExecuteRequest
    verified_hash: str
    dataframe: Optional[pd.DataFrame]
    context: Dict[str, Any]
    task_results: List[TaskResultSchema]
    validation_results: ValidationResultsSchema
    final_report: Optional[FinalReportSchema]
    execution_status: str


def _topological_order(tasks: List[TaskItem]) -> List[TaskItem]:
    """Order tasks respecting declared dependencies while preserving original order."""
    by_id = {t.id: t for t in tasks}
    visited = set()
    visiting = set()
    ordered: List[TaskItem] = []

    def visit(task_id: str):
        if task_id in visited:
            return
        if task_id in visiting:
            raise ValueError(f"Circular dependency detected involving task '{task_id}'")
        visiting.add(task_id)
        task = by_id[task_id]
        for dep_id in task.dependencies:
            if dep_id in by_id:
                visit(dep_id)
        visiting.remove(task_id)
        visited.add(task_id)
        ordered.append(task)

    for t in tasks:
        visit(t.id)
    return ordered


class ExecutionAgent:
    """
    Agent 2: Execution & Validation Agent orchestrated via LangGraph.
    Verifies explicit SHA-256 approval, executes deterministic Pandas tools,
    validates outputs, and compiles a verified Markdown report.
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        gemini_client: Optional[GeminiClient] = None,
    ):
        self.settings = settings or get_settings()
        self.gemini_client = gemini_client or GeminiClient(self.settings)
        self.graph = self._build_graph()

    def _verify_approval(self, state: ExecutionState) -> ExecutionState:
        req = state["request"]
        verified_hash = verify_approved_plan(req.approved_plan)
        context: Dict[str, Any] = {
            "workflow_id": req.workflow_id,
            "workflow_name": req.approved_plan.workflow_name or "AutoFlow Workflow",
            "objective": req.approved_plan.objective or req.original_request,
        }
        return {"verified_hash": verified_hash, "context": context}

    def _load_dataset(self, state: ExecutionState) -> ExecutionState:
        req = state["request"]
        if not req.file_path:
            return {"dataframe": None}

        safe_path = validate_csv_path(
            file_path=req.file_path,
            allowed_dirs=self.settings.get_allowed_upload_dirs(),
            max_size_bytes=self.settings.MAX_CSV_SIZE_BYTES,
        )
        df = load_csv_dataframe(safe_path)
        return {"dataframe": df}

    def _execute_tasks(self, state: ExecutionState) -> ExecutionState:
        req = state["request"]
        df = state.get("dataframe")
        context = state["context"]

        ordered_tasks = _topological_order(req.approved_plan.tasks)
        results: List[TaskResultSchema] = []
        failed_ids = set()

        for task in ordered_tasks:
            # Skip task if any upstream dependency failed
            if any(dep in failed_ids for dep in task.dependencies):
                failed_ids.add(task.id)
                results.append(
                    TaskResultSchema(
                        taskId=task.id,
                        taskName=task.name,
                        toolUsed=task.tool,
                        status="skipped",
                        outputData={"reason": "Upstream dependency failed"},
                        durationMs=0,
                    )
                )
                continue

            handler = TOOL_REGISTRY.get(task.tool)
            if handler is None:
                failed_ids.add(task.id)
                results.append(
                    TaskResultSchema(
                        taskId=task.id,
                        taskName=task.name,
                        toolUsed=task.tool,
                        status="failed",
                        outputData={"error": f"Unauthorized tool: {task.tool}"},
                        durationMs=0,
                    )
                )
                continue

            t0 = time.perf_counter()
            try:
                output = handler(df, task.model_dump(), context)
                elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
                results.append(
                    TaskResultSchema(
                        taskId=task.id,
                        taskName=task.name,
                        toolUsed=task.tool,
                        status="success",
                        outputData=output,
                        durationMs=elapsed_ms,
                    )
                )
            except Exception as exc:
                elapsed_ms = max(1, int((time.perf_counter() - t0) * 1000))
                failed_ids.add(task.id)
                results.append(
                    TaskResultSchema(
                        taskId=task.id,
                        taskName=task.name,
                        toolUsed=task.tool,
                        status="failed",
                        outputData={"error": str(exc)},
                        durationMs=elapsed_ms,
                    )
                )

        status = "Failed" if failed_ids else "Completed"
        return {"task_results": results, "execution_status": status}

    def _validate_outputs(self, state: ExecutionState) -> ExecutionState:
        df = state.get("dataframe")
        context = state["context"]
        checks: List[ValidationCheckSchema] = []
        missing_fields: List[str] = []
        discrepancies: List[str] = []

        # 1. Approval hash check
        checks.append(
            ValidationCheckSchema(
                checkName="approval_hash_integrity",
                passed=bool(state.get("verified_hash")),
                details="SHA-256 hash matches canonicalized approved plan tasks.",
            )
        )

        # 2. Dataset sanity check
        if df is not None:
            has_rows = len(df) > 0 and len(df.columns) > 0
            checks.append(
                ValidationCheckSchema(
                    checkName="dataset_non_empty",
                    passed=has_rows,
                    details=f"Loaded {len(df)} rows and {len(df.columns)} columns.",
                )
            )
            # Null distribution check
            null_cols = [str(c) for c in df.columns if df[c].isna().any()]
            missing_fields.extend(null_cols)
            checks.append(
                ValidationCheckSchema(
                    checkName="null_distribution_check",
                    passed=True,
                    details=(
                        "No missing values detected."
                        if not null_cols
                        else f"Columns containing missing values: {', '.join(null_cols)}"
                    ),
                )
            )

        # 3. Aggregation reconciliation check
        analysis = context.get("analysis") or {}
        calculations = context.get("calculations") or {}
        kpis = calculations.get("kpis", {})
        primary_metric = analysis.get("primary_metric")

        if primary_metric and f"total_{primary_metric}" in kpis:
            grand_total = float(kpis[f"total_{primary_metric}"])
            reconciled = True
            for dim, rows in analysis.get("grouped_breakdowns", {}).items():
                grouped_sum = sum(float(r.get("sum") or 0.0) for r in rows)
                if abs(grouped_sum - grand_total) > 0.1:
                    reconciled = False
                    discrepancies.append(
                        f"Grouped sum for '{dim}' ({grouped_sum:.2f}) differs from total ({grand_total:.2f})."
                    )
            checks.append(
                ValidationCheckSchema(
                    checkName="aggregation_reconciliation",
                    passed=reconciled,
                    details=(
                        "All grouped dimension totals reconcile with grand total."
                        if reconciled
                        else "; ".join(discrepancies)
                    ),
                )
            )

        # 4. Zero-division / finite KPI check
        non_finite = [
            k for k, v in kpis.items()
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v))
        ]
        if non_finite:
            discrepancies.append(f"Non-finite values in KPIs: {', '.join(non_finite)}")
        checks.append(
            ValidationCheckSchema(
                checkName="finite_arithmetic_check",
                passed=len(non_finite) == 0,
                details="All deterministic numerical KPIs are finite and division-by-zero safe.",
            )
        )

        # Surface anomalies detected during csv_analysis
        for anom in analysis.get("anomalies", []):
            discrepancies.append(f"Anomaly detected ({anom.get('type')}): {anom}")

        is_valid = all(c.passed for c in checks) and state.get("execution_status") == "Completed"
        return {
            "validation_results": ValidationResultsSchema(
                isValid=is_valid,
                checksPerformed=checks,
                missingFields=missing_fields,
                discrepancies=discrepancies,
            )
        }

    def _synthesize_report(self, state: ExecutionState) -> ExecutionState:
        df = state.get("dataframe")
        context = state["context"]

        if state.get("execution_status") != "Completed":
            return {"final_report": None}

        verified_metrics = {
            "inspection": {
                k: v
                for k, v in (context.get("inspection") or {}).items()
                if k != "sample_rows"
            },
            "numeric_summary": (context.get("analysis") or {}).get("numeric_summary", {}),
            "kpis": (context.get("calculations") or {}).get("kpis", {}),
            "anomalies": (context.get("analysis") or {}).get("anomalies", []),
        }
        qualitative = self.gemini_client.synthesize_findings(
            objective=context.get("objective", ""),
            verified_metrics=verified_metrics,
        )
        if qualitative:
            context["qualitative_synthesis"] = qualitative

        # Compile or refresh final report if report_generation ran or wasn't yet formatted with synthesis
        report_dict = context.get("final_report")
        if report_dict is None or context.get("qualitative_synthesis"):
            report_dict = run_report_generation(df, {"id": "final_report"}, context)

        return {"final_report": FinalReportSchema.model_validate(report_dict)}

    def _build_graph(self):
        builder = StateGraph(ExecutionState)
        builder.add_node("verify_approval", self._verify_approval)
        builder.add_node("load_dataset", self._load_dataset)
        builder.add_node("execute_tasks", self._execute_tasks)
        builder.add_node("validate_outputs", self._validate_outputs)
        builder.add_node("synthesize_report", self._synthesize_report)

        builder.add_edge(START, "verify_approval")
        builder.add_edge("verify_approval", "load_dataset")
        builder.add_edge("load_dataset", "execute_tasks")
        builder.add_edge("execute_tasks", "validate_outputs")
        builder.add_edge("validate_outputs", "synthesize_report")
        builder.add_edge("synthesize_report", END)
        return builder.compile()

    def run(self, request: ExecuteRequest) -> ExecuteResponse:
        final_state = self.graph.invoke({"request": request})
        error_details = None
        if final_state["execution_status"] == "Failed":
            failed_msgs = [
                f"{r.taskName}: {r.outputData.get('error', 'Task failed')}"
                for r in final_state["task_results"]
                if r.status == "failed" and isinstance(r.outputData, dict)
            ]
            error_details = ErrorDetailsSchema(
                code="COMPATIBILITY_OR_EXECUTION_ERROR",
                message="; ".join(failed_msgs) if failed_msgs else "One or more workflow tasks failed.",
            )

        return ExecuteResponse(
            execution_status=final_state["execution_status"],
            task_results=final_state["task_results"],
            validation_results=final_state["validation_results"],
            final_report=final_state.get("final_report"),
            error_details=error_details,
        )
