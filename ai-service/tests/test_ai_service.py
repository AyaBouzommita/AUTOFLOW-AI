from pathlib import Path
from typing import Any, Dict, Optional
from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.llm.gemini_client import GeminiUnavailableError
from app.main import create_app
from app.schemas import TaskItem, WorkflowPlan
from app.security import compute_plan_hash


SAMPLE_CSV = Path(__file__).resolve().parent.parent.parent / "sample-data" / "sales-sample.csv"


class MockSuccessGeminiClient:
    """Test-only mock simulating structured Gemini Planner & Synthesis responses."""

    def generate_plan(
        self,
        original_request: str,
        file_metadata: Optional[Dict[str, Any]] = None,
    ) -> WorkflowPlan:
        return WorkflowPlan(
            workflow_name="Sales Revenue & Anomaly Audit",
            objective=original_request,
            tasks=[
                TaskItem(
                    id="task_1",
                    name="Inspect Sales CSV",
                    description="Inspect columns, row count, data types, and missing values.",
                    tool="csv_inspection",
                    dependencies=[],
                    expected_output="Schema summary and null counts",
                ),
                TaskItem(
                    id="task_2",
                    name="Analyze Revenue by Region & Category",
                    description="Compute statistical summaries, grouped revenue, and check arithmetic mismatches.",
                    tool="csv_analysis",
                    dependencies=["task_1"],
                    expected_output="Descriptive stats and regional breakdowns",
                ),
                TaskItem(
                    id="task_3",
                    name="Calculate Verified KPIs",
                    description="Compute total revenue, average order value, and percentage shares.",
                    tool="calculator",
                    dependencies=["task_2"],
                    expected_output="Deterministic KPI dictionary",
                ),
                TaskItem(
                    id="task_4",
                    name="Compile Markdown Report",
                    description="Generate verified stakeholder report from Pandas metrics.",
                    tool="report_generation",
                    dependencies=["task_3"],
                    expected_output="Structured Markdown business report",
                ),
            ],
        )

    def synthesize_findings(
        self,
        objective: str,
        verified_metrics: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        return {
            "summary": "Deterministic analysis across 15 sales orders verified without discrepancies.",
            "recommendations": [
                "Prioritize Electronics inventory in North America and Asia Pacific.",
                "Expand Standing Desk Pro promotions in Europe.",
            ],
        }


class MockUnavailableGeminiClient:
    """Test-only mock simulating HTTP 503 unavailability from Google Gemini."""

    def generate_plan(
        self,
        original_request: str,
        file_metadata: Optional[Dict[str, Any]] = None,
    ) -> WorkflowPlan:
        raise GeminiUnavailableError("Google Gemini API returned 503 Service Unavailable.")

    def synthesize_findings(
        self,
        objective: str,
        verified_metrics: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        return None


def _build_valid_approved_plan():
    tasks = MockSuccessGeminiClient().generate_plan("Analyze sales CSV").tasks
    plan_hash = compute_plan_hash(tasks)
    return {
        "version": 1,
        "hash": plan_hash,
        "workflow_name": "Sales Revenue & Anomaly Audit",
        "objective": "Analyze sales CSV",
        "tasks": [t.model_dump() for t in tasks],
    }


def test_health_endpoint():
    app = create_app(settings=Settings(GEMINI_API_KEY=""), gemini_client=MockSuccessGeminiClient())
    client = TestClient(app)

    res = client.get("/ai/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "autoflow-ai-service"
    assert body["agents"] == ["planner_agent", "execution_validation_agent"]
    assert body["gemini_configured"] is False


def test_generate_structured_plan():
    app = create_app(gemini_client=MockSuccessGeminiClient())
    client = TestClient(app)

    res = client.post(
        "/ai/plan",
        json={
            "workflow_id": "wf_123",
            "user_id": "user_456",
            "original_request": "Analyze Q1 sales revenue by region and product category",
            "file_metadata": {
                "originalName": "sales-sample.csv",
                "rowCount": 15,
                "columnCount": 10,
                "columns": ["order_id", "region", "total_revenue"],
            },
        },
    )
    assert res.status_code == 200
    plan = res.json()
    assert plan["workflow_name"] == "Sales Revenue & Anomaly Audit"
    assert len(plan["tasks"]) == 4
    assert [t["tool"] for t in plan["tasks"]] == [
        "csv_inspection",
        "csv_analysis",
        "calculator",
        "report_generation",
    ]


def test_plan_schema_rejects_unauthorized_tool():
    with pytest.raises(Exception):
        WorkflowPlan(
            workflow_name="Bad Plan",
            objective="Run arbitrary shell command",
            tasks=[
                {
                    "id": "task_1",
                    "name": "Evil Task",
                    "description": "Execute arbitrary python code",
                    "tool": "python_repl",
                    "dependencies": [],
                    "expected_output": "Shell output",
                }
            ],
        )


def test_execute_real_sample_csv_deterministically():
    assert SAMPLE_CSV.exists(), f"Missing sample CSV at {SAMPLE_CSV}"

    app = create_app(gemini_client=MockSuccessGeminiClient())
    client = TestClient(app)

    approved_plan = _build_valid_approved_plan()
    res = client.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_123",
            "user_id": "user_456",
            "original_request": "Analyze sales CSV revenue and anomalies",
            "approved_plan": approved_plan,
            "file_path": str(SAMPLE_CSV),
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["execution_status"] == "Completed"
    assert body["validation_results"]["isValid"] is True
    assert len(body["task_results"]) == 4
    assert all(r["status"] == "success" for r in body["task_results"])

    # Verify exact Pandas deterministic sum of sales-sample.csv
    # total_revenue = 25487.80, units_sold = 12+4+25+2+40+80+8+6+5+10+30+9+15+1+50 = 297
    calc_output = body["task_results"][2]["outputData"]["kpis"]
    assert calc_output["total_records"] == 15
    assert calc_output["total_total_revenue"] == 25487.8
    assert calc_output["total_units_sold"] == 297

    report = body["final_report"]
    assert report is not None
    assert "25,487.80" in report["markdownContent"]


def test_reject_invalid_request_and_path_traversal():
    app = create_app(gemini_client=MockSuccessGeminiClient())
    client = TestClient(app)

    # Short invalid prompt on /ai/plan
    bad_plan = client.post(
        "/ai/plan",
        json={
            "workflow_id": "wf_1",
            "user_id": "user_1",
            "original_request": "hi",
        },
    )
    assert bad_plan.status_code == 422

    # Path traversal attempt on /ai/execute
    approved_plan = _build_valid_approved_plan()
    traversal = client.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_1",
            "user_id": "user_1",
            "original_request": "Read unauthorized system file",
            "approved_plan": approved_plan,
            "file_path": "C:\\Windows\\System32\\drivers\\etc\\hosts",
        },
    )
    assert traversal.status_code == 403


def test_reject_execution_without_valid_approval():
    app = create_app(gemini_client=MockSuccessGeminiClient())
    client = TestClient(app)

    # 1. Missing approved_plan
    res_missing = client.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_1",
            "user_id": "user_1",
            "original_request": "Try executing without approval",
            "file_path": str(SAMPLE_CSV),
        },
    )
    assert res_missing.status_code == 422

    # 2. Tampered task with stale hash (SHA-256 mismatch)
    tampered = _build_valid_approved_plan()
    tampered["tasks"][0]["name"] = "Tampered Inspection Task"
    res_tampered = client.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_1",
            "user_id": "user_1",
            "original_request": "Try executing tampered plan",
            "approved_plan": tampered,
            "file_path": str(SAMPLE_CSV),
        },
    )
    assert res_tampered.status_code == 403
    assert "hash mismatch" in res_tampered.json()["detail"].lower()


def test_gemini_unavailability_returns_503():
    app = create_app(
        settings=Settings(GEMINI_API_KEY=""),
        gemini_client=MockUnavailableGeminiClient(),
    )
    client = TestClient(app)

    res = client.post(
        "/ai/plan",
        json={
            "workflow_id": "wf_1",
            "user_id": "user_1",
            "original_request": "Analyze trends in CSV",
        },
    )
    assert res.status_code == 503
    assert "unavailable" in res.json()["detail"].lower()


def test_execute_hr_domain_csv_picks_salary_and_builds_complete_report(tmp_path):
    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    hr_csv = temp_dir / "hr_test_sample.csv"
    hr_csv.write_text(
        "employee_id,department,role,salary,bonus\n"
        "101,Engineering,Backend,72000,5000\n"
        "102,Engineering,Frontend,68000,4500\n"
        "103,Marketing,Lead,54000,3000\n"
        "104,Operations,Manager,60000,3500\n",
        encoding="utf-8",
    )

    try:
        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)
        approved_plan = _build_valid_approved_plan()

        res = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_hr",
                "user_id": "user_1",
                "original_request": "Analyze salary and bonus distribution by department",
                "approved_plan": approved_plan,
                "file_path": str(hr_csv),
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["execution_status"] == "Completed"
        assert body["validation_results"]["isValid"] is True

        analysis_out = body["task_results"][1]["outputData"]
        assert analysis_out["primary_metric"] == "salary"
        assert "bonus" in analysis_out["numeric_summary"]

        md = body["final_report"]["markdownContent"]
        assert "254,000.00" in md  # Total salary = 72k+68k+54k+60k
        assert "16,000.00" in md   # Total bonus in numeric summary table
        assert "Engineering" in md
    finally:
        if hr_csv.exists():
            hr_csv.unlink()


def test_execute_categorical_only_csv_without_numeric_columns():
    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    cat_csv = temp_dir / "tickets_categorical.csv"
    cat_csv.write_text(
        "ticket_id,category,priority,status\n"
        "T1,Billing,High,Open\n"
        "T2,Billing,Low,Closed\n"
        "T3,Technical,High,Open\n"
        "T4,Account,Medium,Closed\n",
        encoding="utf-8",
    )

    try:
        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)
        approved_plan = _build_valid_approved_plan()

        res = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_cat",
                "user_id": "user_1",
                "original_request": "Summarize support tickets by category and priority",
                "approved_plan": approved_plan,
                "file_path": str(cat_csv),
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["execution_status"] == "Completed"
        assert body["validation_results"]["isValid"] is True

        calc_kpis = body["task_results"][2]["outputData"]["kpis"]
        assert "categorical_shares" in calc_kpis
        assert "Billing" in body["final_report"]["markdownContent"]
    finally:
        if cat_csv.exists():
            cat_csv.unlink()


def test_execute_incompatible_or_missing_csv_returns_clear_error():
    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    empty_rows_csv = temp_dir / "headers_only.csv"
    empty_rows_csv.write_text("col_a,col_b\n", encoding="utf-8")

    try:
        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)
        approved_plan = _build_valid_approved_plan()

        # 1. Missing CSV
        res_no_file = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_missing",
                "user_id": "user_1",
                "original_request": "Analyze dataset",
                "approved_plan": approved_plan,
                "file_path": None,
            },
        )
        assert res_no_file.status_code == 200
        body_missing = res_no_file.json()
        assert body_missing["execution_status"] == "Failed"
        assert "no dataset was provided" in body_missing["error_details"]["message"].lower()

        # 2. Headers-only CSV (0 rows)
        res_empty = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_empty",
                "user_id": "user_1",
                "original_request": "Analyze empty dataset",
                "approved_plan": approved_plan,
                "file_path": str(empty_rows_csv),
            },
        )
        assert res_empty.status_code == 200
        body_empty = res_empty.json()
        assert body_empty["execution_status"] == "Failed"
        assert "0 data rows" in body_empty["error_details"]["message"].lower()
    finally:
        if empty_rows_csv.exists():
            empty_rows_csv.unlink()
