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
Rules:
1. NEVER execute calculations or invent numbers.
2. Adapt naturally to ANY CSV domain (finance, HR, operations, healthcare, logistics, education, sales, etc.) using ONLY the actual columns provided in Dataset Metadata.
3. Assign ONLY authorized tools from this exact set:
   - "csv_inspection": inspect columns, row counts, data types, missing values, duplicates.
   - "csv_analysis": compute Pandas statistical summaries, grouped aggregations, and anomaly checks.
   - "calculator": calculate KPIs, averages, ratios, and percentage shares deterministically.
   - "report_generation": compile verified outputs into a structured Markdown report.
4. Produce between 2 and 6 sequential tasks with unique IDs ("task_1", "task_2", ...), valid dependencies referencing earlier task IDs, and clear expected_output strings.
5. Always end with a "report_generation" task depending on prior analysis/calculation tasks.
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
            "Generate a structured WorkflowPlan JSON matching the schema."
        )

        try:
            response = client.models.generate_content(
                model=self.settings.GEMINI_MODEL,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=PLANNER_SYSTEM_PROMPT,
                    temperature=self.settings.GEMINI_TEMPERATURE,
                    response_mime_type="application/json",
                    response_schema=WorkflowPlan,
                ),
            )
        except genai_errors.APIError as exc:
            status = getattr(exc, "code", None)
            if status == 503:
                raise GeminiUnavailableError(
                    "Google Gemini API returned 503 Service Unavailable."
                ) from exc
            raise GeminiUnavailableError(
                f"Google Gemini API error (status={status}): {exc.message}"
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
                        "findings accurately without changing or inventing any numbers."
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
