from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


AuthorizedTool = Literal[
    "csv_inspection",
    "csv_analysis",
    "calculator",
    "report_generation",
]


DerivedOperation = Literal[
    "ratio",
    "weighted_avg",
    "sum",
    "mean",
    "median",
    "min",
    "max",
    "count",
    "share_percent",
]


class DerivedMetricSpec(BaseModel):
    """Structured derived calculation or ratio formula specified by the Planner Agent."""

    name: str = Field(..., min_length=1, max_length=100)
    operation: DerivedOperation
    numerator: Optional[str] = None
    denominator: Optional[str] = None
    column: Optional[str] = None
    description: Optional[str] = None


class FilterCondition(BaseModel):
    """Structured read-only filter predicate specified by the Planner Agent."""

    column: str = Field(..., min_length=1, max_length=120)
    operator: Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "contains"] = "eq"
    value: Any = None


class TaskParameters(BaseModel):
    """Explicit execution directives from Planner Agent (columns, group-by, formulas, filters, sorting)."""

    columns: List[str] = Field(default_factory=list)
    metrics: List[str] = Field(default_factory=list)
    group_by: List[str] = Field(default_factory=list)
    operations: List[str] = Field(default_factory=list)
    derived_metrics: List[DerivedMetricSpec] = Field(default_factory=list)
    group_combinations: Optional[List[List[str]]] = None
    sort_by: Optional[str] = None
    sort_stat: Optional[Literal["sum", "mean", "median", "min", "max", "count"]] = None
    sort_order: Optional[Literal["asc", "desc"]] = None
    limit: Optional[int] = Field(default=None, ge=1, le=1000)
    filters: Optional[List[FilterCondition]] = None


class TaskItem(BaseModel):
    """Single atomic task in a structured Planner Agent workflow plan."""

    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=2, max_length=150)
    description: str = Field(..., min_length=3, max_length=1000)
    tool: AuthorizedTool
    dependencies: List[str] = Field(default_factory=list)
    expected_output: str = Field(..., min_length=2, max_length=500)
    parameters: Optional[TaskParameters] = None

    @field_validator("id", "name", "description", "expected_output")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank or whitespace only")
        return cleaned


class WorkflowPlan(BaseModel):
    """Validated Planner Agent structured plan output conforming to Express & Mongoose."""

    workflow_name: str = Field(..., min_length=1, max_length=150)
    objective: str = Field(..., min_length=5, max_length=4000)
    tasks: List[TaskItem] = Field(..., min_length=1, max_length=12)

    @field_validator("tasks")
    @classmethod
    def validate_task_ids_and_dependencies(cls, tasks: List[TaskItem]) -> List[TaskItem]:
        ids = [t.id for t in tasks]
        if len(ids) != len(set(ids)):
            raise ValueError("Task IDs within a plan must be unique")

        known_ids = set(ids)
        for t in tasks:
            if t.id in t.dependencies:
                raise ValueError(f"Task '{t.id}' cannot depend on itself")
            unknown = [dep for dep in t.dependencies if dep not in known_ids]
            if unknown:
                raise ValueError(
                    f"Task '{t.id}' references unknown dependencies: {', '.join(unknown)}"
                )
        return tasks


class PlanRequest(BaseModel):
    """Contract matching Express aiService.generatePlan payload."""

    workflow_id: str = Field(..., min_length=1)
    user_id: str = Field(..., min_length=1)
    original_request: str = Field(..., min_length=5, max_length=4000)
    file_metadata: Optional[Dict[str, Any]] = None


class ApprovedPlanPayload(BaseModel):
    """Approved plan structure verified by Express and re-verified by FastAPI."""

    version: int = Field(..., ge=1)
    hash: str = Field(..., min_length=64, max_length=64, pattern=r"^[a-fA-F0-9]{64}$")
    workflow_name: Optional[str] = None
    objective: Optional[str] = None
    tasks: List[TaskItem] = Field(..., min_length=1)


class ExecuteRequest(BaseModel):
    """Contract matching Express aiService.executeWorkflow payload."""

    workflow_id: str = Field(..., min_length=1)
    user_id: str = Field(..., min_length=1)
    original_request: str = Field(..., min_length=5, max_length=4000)
    approved_plan: ApprovedPlanPayload
    file_path: Optional[str] = None


class TaskResultSchema(BaseModel):
    """Matches Mongoose WorkflowExecution taskResultSchema."""

    taskId: str
    taskName: str
    toolUsed: AuthorizedTool
    status: Literal["success", "failed", "skipped"]
    outputData: Any = None
    durationMs: int = 0


class ValidationCheckSchema(BaseModel):
    """Matches Mongoose validationCheckSchema."""

    checkName: str
    passed: bool
    details: str = ""


class ValidationResultsSchema(BaseModel):
    """Matches Mongoose validationResultsSchema."""

    isValid: bool
    checksPerformed: List[ValidationCheckSchema] = Field(default_factory=list)
    missingFields: List[str] = Field(default_factory=list)
    discrepancies: List[str] = Field(default_factory=list)


class FinalReportSchema(BaseModel):
    """Matches Mongoose finalReportSchema."""

    summary: str
    markdownContent: str
    tables: List[Dict[str, Any]] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)


class ErrorDetailsSchema(BaseModel):
    """Matches Mongoose errorDetailsSchema."""

    code: str = "EXECUTION_ERROR"
    message: str


class ExecuteResponse(BaseModel):
    """Contract expected by Express executionController.executeWorkflow."""

    execution_status: Literal["Completed", "Failed"]
    task_results: List[TaskResultSchema]
    validation_results: ValidationResultsSchema
    final_report: Optional[FinalReportSchema] = None
    error_details: Optional[ErrorDetailsSchema] = None


class HealthResponse(BaseModel):
    status: str
    service: str
    model: str
    gemini_configured: bool
    agents: List[str]
