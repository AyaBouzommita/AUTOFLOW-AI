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
        explicit_plan_dimensions: List[str] = []
        seen_dims = set()
        report_task: Optional[Dict[str, Any]] = None
        for t in req.approved_plan.tasks:
            if t.parameters:
                for dim in (t.parameters.group_by or []):
                    if dim not in seen_dims:
                        seen_dims.add(dim)
                        explicit_plan_dimensions.append(dim)
                for combo in (t.parameters.group_combinations or []):
                    if len(combo) >= 2:
                        combo_key = " × ".join(combo)
                        if combo_key not in seen_dims:
                            seen_dims.add(combo_key)
                            explicit_plan_dimensions.append(combo_key)
            if t.tool == "report_generation":
                report_task = t.model_dump()

        context: Dict[str, Any] = {
            "workflow_id": req.workflow_id,
            "workflow_name": req.approved_plan.workflow_name or "AutoFlow Workflow",
            "objective": req.approved_plan.objective or req.original_request,
            "plan_tasks": [t.model_dump() for t in req.approved_plan.tasks],
            "has_explicit_plan_parameters": any(t.parameters is not None for t in req.approved_plan.tasks),
            "explicit_plan_dimensions": explicit_plan_dimensions,
            "report_task": report_task,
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

        # 3. Aggregation reconciliation check across ALL target metrics and dimensions
        # Uses untruncated pre-limit sums so Top-N/Bottom-N tables still reconcile faithfully.
        analysis = context.get("analysis") or {}
        calculations = context.get("calculations") or {}
        kpis = calculations.get("kpis", {})
        multi_breakdowns = analysis.get("multi_metric_breakdowns") or {}
        untruncated_sums = analysis.get("untruncated_grouped_sums") or {}
        target_metrics = analysis.get("target_metrics") or (
            [analysis["primary_metric"]] if analysis.get("primary_metric") else []
        )

        dims_for_recon = list(untruncated_sums.keys()) or list(multi_breakdowns.keys())
        if dims_for_recon and target_metrics:
            dimension_metrics = analysis.get("dimension_metrics") or {}
            reconciled = True
            for dim in dims_for_recon:
                dim_metric_list = dimension_metrics.get(dim) or target_metrics
                rows = multi_breakdowns.get(dim, [])
                dim_untrunc = untruncated_sums.get(dim) or {}
                for m in dim_metric_list:
                    total_key = f"total_{m}"
                    if total_key not in kpis:
                        continue
                    grand_total = float(kpis[total_key])
                    if m in dim_untrunc:
                        grouped_sum = float(dim_untrunc[m])
                    else:
                        grouped_sum = sum(
                            float((r.get("metrics", {}).get(m) or {}).get("sum") or 0.0)
                            for r in rows
                        )
                    if abs(grouped_sum - grand_total) > 0.1:
                        reconciled = False
                        discrepancies.append(
                            f"Grouped sum of '{m}' for '{dim}' ({grouped_sum:.2f}) differs from total ({grand_total:.2f})."
                        )
            checks.append(
                ValidationCheckSchema(
                    checkName="aggregation_reconciliation",
                    passed=reconciled,
                    details=(
                        f"All grouped dimension totals reconcile with grand totals for metrics: {', '.join(target_metrics)}."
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

        # 5. Separate data-quality defects from statistical IQR outlier observations
        anomalies = analysis.get("anomalies", [])
        quality_anomalies = [a for a in anomalies if a.get("type") != "iqr_outliers"]
        outlier_anomalies = [a for a in anomalies if a.get("type") == "iqr_outliers"]

        for anom in quality_anomalies:
            discrepancies.append(f"Data quality anomaly ({anom.get('type')}) in '{anom.get('column', 'dataset')}': {anom.get('count', 0)} record(s)")

        if outlier_anomalies or analysis.get("iqr_checks"):
            outlier_summary = (
                ", ".join(f"{o.get('column')}: {o.get('count')} outlier(s)" for o in outlier_anomalies)
                if outlier_anomalies
                else "no statistical outliers detected"
            )
            checks.append(
                ValidationCheckSchema(
                    checkName="statistical_outlier_review",
                    passed=True,
                    details=f"IQR outlier observation summary (not treated as data corruption): {outlier_summary}.",
                )
            )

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

        # Strict plan compliance: do NOT generate a final report if report_generation was not in the approved plan.
        report_task = context.get("report_task")
        if not report_task:
            return {"final_report": None}

        analysis = context.get("analysis") or {}
        calculations = context.get("calculations") or {}
        verified_metrics = {
            "inspection": {
                k: v
                for k, v in (context.get("inspection") or {}).items()
                if k != "sample_rows"
            },
            "active_filters": analysis.get("filters_applied") or context.get("active_filters") or [],
            "sort_metadata": analysis.get("sort_metadata") or {},
            "numeric_summary": analysis.get("numeric_summary", {}),
            "kpis": calculations.get("kpis", {}),
            "requested_kpis": calculations.get("requested_kpis", {}),
            "derived_results": calculations.get("derived_results", {}),
            "iqr_checks": analysis.get("iqr_checks", []),
            "anomalies": analysis.get("anomalies", []),
        }
        try:
            qualitative = self.gemini_client.synthesize_findings(
                objective=context.get("objective", ""),
                verified_metrics=verified_metrics,
            )
            if qualitative:
                context["qualitative_synthesis"] = qualitative
                context["synthesis_status"] = "generated"
            else:
                context["synthesis_status"] = "deterministic_only"
        except Exception as exc:
            context["synthesis_status"] = "deterministic_fallback"
            err_msg = str(exc)
            if any(tok in err_msg.lower() for tok in ("429", "resource_exhausted", "quota")):
                context["synthesis_reason"] = (
                    "Gemini API quota/rate limit exceeded (429). Deterministic fallback active — "
                    "check your API quota or upgrade to Pro to restore AI qualitative synthesis."
                )
            else:
                context["synthesis_reason"] = (
                    f"AI provider did not respond ({err_msg}). Deterministic fallback active."
                )

        report_dict = run_report_generation(df, report_task, context)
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
