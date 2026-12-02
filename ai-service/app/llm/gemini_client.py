import json
from typing import Any, Dict, Optional
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.schemas import WorkflowPlan


class GeminiUnavailableError(Exception):
    """Raised when Gemini API is unconfigured, unreachable, or returns 503."""

    def __init__(self, message: str = "Gemini LLM service is currently unavailable."):
        super().__init__(message)
        self.message = message


class QualitativeSynthesis(BaseModel):
    summary: str = Field(..., min_length=10, max_length=1000)
    recommendations: list[str] = Field(..., min_length=1, max_length=5)


PLANNER_SYSTEM_PROMPT = """You are Agent 1 (Planner Agent) for AutoFlow AI.
Your ONLY role is to decompose a user's analytics request and dataset metadata into a structured, deterministic JSON execution plan.

CORE RULES:
1. NEVER execute calculations, invent numbers, or claim results.
2. Use ONLY exact column names present in Dataset Metadata. Adapt to any CSV domain.
3. Assign ONLY these authorized tools:
   - "csv_inspection": inspect columns, row counts, data types, missing values, duplicate rows, and duplicate business identifiers.
   - "csv_analysis": compute requested statistical summaries, grouped aggregations, and anomaly checks.
   - "calculator": calculate explicitly requested KPIs, totals, averages, ratios, weighted averages, and percentage shares.
   - "report_generation": compile verified outputs into a structured Markdown report.

PARAMETER RULES:
4. For EVERY task involving columns, groupings, or calculations, populate `parameters` explicitly:
   - `columns`: exact relevant column names to inspect or use.
   - `metrics`: only the numeric columns whose values the user asks to summarize, compare, aggregate, or check for outliers. Do NOT automatically include every numeric column in the dataset. NEVER put identifier or non-numeric columns (such as employee_id, order_id, department, region) into `metrics`, even when counting records (`"count"` computes group row counts automatically).
   - `group_by`: only genuine analytical dimensions the user asks to compare or break down results by, such as department, region, category, or month.
   - `operations`: only applicable operations from ["inspect", "missing_values", "duplicates", "sum", "mean", "median", "min", "max", "count", "ratio", "weighted_avg", "share_percent", "outliers"].
   - `derived_metrics`: whenever a ratio, per-unit metric, or weighted average is requested, include an explicit item with `name`, `operation` ("ratio" or "weighted_avg"), and the exact source columns in `numerator` and `denominator` (or `column` where applicable).
   - `group_combinations` (optional): list of column pairs/tuples ONLY when the user explicitly requests a joint/composite breakdown across multiple dimensions together (e.g. `[["department", "region"]]`). Leave omitted/null when dimensions are requested separately.
   - `sort_by`, `sort_stat`, `sort_order`, `limit` (optional): populate ONLY when ranking/sorting or top-N/bottom-N is requested (e.g. "rank by average performance_score" -> `sort_by: "performance_score"`, `sort_stat: "mean"`, `sort_order: "desc"`).
   - `filters` (optional): list of `{ "column": "...", "operator": "eq|ne|gt|gte|lt|lte|in|contains", "value": ... }` ONLY when the user explicitly asks to restrict the dataset subset (e.g. "only completed orders", "where region = Europe"). NEVER add `filters` on anomaly-detection, invalid-value, negative-value, or outlier tasks (e.g. "flag negative shipping days or unusual discounts") — leave `filters` null/empty so anomaly and IQR checks run across the full dataset.

5. CRITICAL — IDENTIFIERS ARE NOT GROUPING DIMENSIONS:
   - Columns such as employee_id, customer_id, order_id, transaction_id, record_id, and other primary/business keys are identifiers.
   - If the user says "identify affected employees by employee_id", "show the order IDs for outliers", "list customers by customer_id", or similar, use the identifier to label or locate affected records. Do NOT put it in `group_by`.
   - Use `group_by` for an identifier ONLY if the user explicitly requests an analytical grouping by that identifier (for example, "aggregate revenue grouped by customer_id").
   - A request to detect duplicates of an identifier belongs to csv_inspection with the identifier in `columns`; it is not a grouped analysis.
   - Do not interpret the word "by" alone as a request for group_by. Determine whether the phrase means comparison/aggregation or merely identifying records.

6. Keep requested metrics, grouping dimensions, and record identifiers separate:
   - Example: "Compare average salary by department and region; identify employees with unusual bonuses by employee_id."
     `metrics` should include salary and annual_bonus (as relevant to the requested calculations); `group_by` should contain department and region only; employee_id is a record identifier, not a grouping dimension.
   - Do not add unrequested dimensions or metrics merely because they exist in metadata.

7. If the user asks for a column not present in Dataset Metadata, do NOT silently substitute another column. Preserve the requested name in the relevant parameter so validation can flag the incompatibility explicitly.

8. Produce between 2 and 6 sequential tasks with unique IDs ("task_1", "task_2", ...), valid dependencies referencing earlier task IDs, and clear expected_output strings.
9. Include an inspection task when data quality, missing values, duplicates, or duplicate identifiers are requested.
10. Include an analysis task for requested summaries, group comparisons, or outlier detection.
11. Include a calculator task only when a distinct requested calculation is not already covered by csv_analysis.
12. Always end with a report_generation task depending on the prior analysis/calculation tasks.
13. Do not invent extra breakdowns, rankings, KPIs, or derived formulas that the user did not request.

Return ONLY valid JSON matching the WorkflowPlan schema:
{
  "workflow_name": "Short title",
  "objective": "User objective",
  "tasks": [
    {
      "id": "task_1",
      "name": "Task title",
      "description": "What to do",
      "tool": "csv_inspection",
      "dependencies": [],
      "expected_output": "Expected output description",
      "parameters": {
        "columns": ["exact_column_name"],
        "metrics": [],
        "group_by": [],
        "operations": ["inspect"],
        "derived_metrics": []
      }
    }
  ]
}
"""


class GeminiClient:
    """Wrapper around official google-genai SDK."""

    def __init__(self, settings: Optional[Settings] = None):
        self.settings = settings or get_settings()

    def _get_sdk_client(self) -> genai.Client:
        if not self.settings.is_gemini_configured:
            raise GeminiUnavailableError(
                "Gemini API key is not configured on the AI service."
            )
        return genai.Client(api_key=self.settings.GEMINI_API_KEY)

    def generate_plan(
        self,
        original_request: str,
        file_metadata: Optional[Dict[str, Any]] = None,
    ) -> WorkflowPlan:
        """Invoke Gemini via google-genai to generate a validated WorkflowPlan."""
        client = self._get_sdk_client()

        metadata_summary = json.dumps(file_metadata, ensure_ascii=False) if file_metadata else "No CSV metadata provided."
        user_prompt = (
            f"User Objective:\n{original_request}\n\n"
            f"Dataset Metadata:\n{metadata_summary}\n\n"
            "Generate a structured WorkflowPlan. Follow the identifier-versus-dimension "
            "rules exactly. Return all required task parameters explicitly."
        )

        try:
            response = client.models.generate_content(
                model=self.settings.GEMINI_MODEL,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=PLANNER_SYSTEM_PROMPT,
                    temperature=self.settings.GEMINI_TEMPERATURE,
                    response_mime_type="application/json",
                ),
            )
        except genai_errors.APIError as exc:
            status = getattr(exc, "code", None)
            if status == 503:
                raise GeminiUnavailableError(
                    "Google Gemini API returned 503 Service Unavailable. The AI provider is temporarily unreachable — please retry shortly."
                ) from exc
            if status == 429:
                raise GeminiUnavailableError(
                    "Google Gemini API quota or rate limit exceeded (429 RESOURCE_EXHAUSTED). Please wait, check your API quota, or upgrade to a Pro/paid plan."
                ) from exc
            raise GeminiUnavailableError(
                f"Google Gemini API error (status={status}): {exc.message}"
            ) from exc
        except TimeoutError as exc:
            raise GeminiUnavailableError(
                f"Google Gemini API request timed out (the AI provider did not respond in time): {exc}"
            ) from exc
        except Exception as exc:
            raise GeminiUnavailableError(
                f"Failed to communicate with Google Gemini API: {exc}"
            ) from exc

        raw_text = getattr(response, "text", None)
        if not raw_text:
            raise GeminiUnavailableError("Google Gemini returned an empty response.")

        try:
            return WorkflowPlan.model_validate_json(raw_text)
        except Exception as exc:
            raise ValueError(f"Gemini plan failed strict schema validation: {exc}") from exc

    def synthesize_findings(
        self,
        objective: str,
        verified_metrics: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """
        Ask Gemini for qualitative executive summary and recommendations from already-verified
        Pandas outputs. Returns None cleanly if Gemini is unavailable so deterministic math
        execution still succeeds without hallucinating numbers.
        """
        if not self.settings.is_gemini_configured:
            return None

        try:
            client = self._get_sdk_client()
            prompt = (
                f"Objective: {objective}\n\n"
                f"Verified Deterministic Metrics (DO NOT alter any number):\n"
                f"{json.dumps(verified_metrics, ensure_ascii=False)}\n\n"
                "Provide a concise executive summary and 2-4 actionable recommendations."
            )
            response = client.models.generate_content(
                model=self.settings.GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=(
                        "You are Agent 2 qualitative synthesizer. Summarize verified business "
                        "findings accurately without changing, omitting, or inventing any numbers. "
                        "Respect applied filters and ranking directions reported in verified_metrics. "
                        "When citing percentages from category_shares, always distinguish "
                        "record_share_percent (share of total records/headcount) from "
                        "metric_share_percent (share of a specific metric's total sum, always "
                        "naming the metric). Never describe a metric's total share as headcount "
                        "or record distribution. Treat IQR outliers as statistical observations to "
                        "review, not automatically data errors. Do not invent causal claims not "
                        "directly supported by the verified numbers."
                    ),
                    temperature=0.2,
                    response_mime_type="application/json",
                    response_schema=QualitativeSynthesis,
                ),
            )
            raw_text = getattr(response, "text", None)
            if not raw_text:
                return None
            parsed = QualitativeSynthesis.model_validate_json(raw_text)
            return parsed.model_dump()
        except Exception:
            return None
