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


def test_plan_driven_multi_metric_and_derived_ratio_on_sales_csv():
    """Verify exact reproduction of user bug report: total_revenue & units_sold by region + revenue/unit."""
    from app.schemas import DerivedMetricSpec, TaskParameters

    tasks = [
        TaskItem(
            id="task_1",
            name="Inspect Missing Values",
            description="Inspect missing values across columns.",
            tool="csv_inspection",
            dependencies=[],
            expected_output="Missing value report",
            parameters=TaskParameters(columns=["region", "total_revenue", "units_sold"], operations=["inspect", "missing_values"]),
        ),
        TaskItem(
            id="task_2",
            name="Aggregate Revenue and Units by Region",
            description="Aggregate total_revenue and units_sold grouped by region.",
            tool="csv_analysis",
            dependencies=["task_1"],
            expected_output="Multi-metric breakdown table by region",
            parameters=TaskParameters(
                metrics=["total_revenue", "units_sold"],
                group_by=["region"],
                operations=["sum", "mean"],
            ),
        ),
        TaskItem(
            id="task_3",
            name="Calculate Average Revenue per Unit by Region",
            description="Compute average revenue per unit by region (total_revenue / units_sold).",
            tool="calculator",
            dependencies=["task_2"],
            expected_output="Derived revenue per unit globally and by region",
            parameters=TaskParameters(
                metrics=["total_revenue", "units_sold"],
                group_by=["region"],
                operations=["ratio", "weighted_avg"],
                derived_metrics=[
                    DerivedMetricSpec(
                        name="avg_revenue_per_unit",
                        operation="ratio",
                        numerator="total_revenue",
                        denominator="units_sold",
                    )
                ],
            ),
        ),
        TaskItem(
            id="task_4",
            name="Generate Executive Report",
            description="Compile verified metrics and regional breakdowns.",
            tool="report_generation",
            dependencies=["task_3"],
            expected_output="Verified Markdown report",
        ),
    ]
    approved = {
        "version": 1,
        "hash": compute_plan_hash(tasks),
        "workflow_name": "Regional Revenue & Unit Economics",
        "objective": "Aggregate total_revenue and units_sold by region and compute revenue per unit.",
        "tasks": [t.model_dump() for t in tasks],
    }

    app = create_app(gemini_client=MockSuccessGeminiClient())
    client = TestClient(app)
    res = client.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_plan_driven",
            "user_id": "u1",
            "original_request": approved["objective"],
            "approved_plan": approved,
            "file_path": str(SAMPLE_CSV),
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["execution_status"] == "Completed"
    assert body["validation_results"]["isValid"] is True

    analysis_out = body["task_results"][1]["outputData"]
    assert analysis_out["primary_metric"] == "total_revenue"
    assert analysis_out["target_metrics"] == ["total_revenue", "units_sold"]
    assert analysis_out["target_dimensions"] == ["region"]

    calc_out = body["task_results"][2]["outputData"]
    kpis = calc_out["kpis"]
    assert kpis["total_total_revenue"] == 25487.8
    assert kpis["total_units_sold"] == 297
    assert kpis["weighted_avg_unit_value"] == 85.82
    assert kpis["avg_revenue_per_unit"] == 85.82

    by_region = {r["group"]: r for r in calc_out["derived_results"]["avg_revenue_per_unit"]["by_dimension"]["region"]}
    assert by_region["North America"]["value"] == 121.32
    assert by_region["Europe"]["value"] == 110.05
    assert by_region["Asia Pacific"]["value"] == 95.98
    assert by_region["Latin America"]["value"] == 19.14

    md = body["final_report"]["markdownContent"]
    assert "total_revenue (Sum)" in md
    assert "units_sold (Sum)" in md
    assert "avg_revenue_per_unit" in md
    assert "121.32" in md
    assert "85.82" in md


def test_text_only_multi_metric_and_per_unit_without_explicit_parameters():
    """Even without task.parameters, text instructions must keep both metrics and avoid weighted_avg=1."""
    tasks = [
        TaskItem(
            id="task_1",
            name="Inspect Missing Values",
            description="Check missing values.",
            tool="csv_inspection",
            dependencies=[],
            expected_output="Null counts",
        ),
        TaskItem(
            id="task_2",
            name="Aggregate total_revenue and units_sold by region",
            description="Group by region and sum total_revenue and units_sold.",
            tool="csv_analysis",
            dependencies=["task_1"],
            expected_output="Regional totals",
        ),
        TaskItem(
            id="task_3",
            name="Calculate average revenue per unit by region",
            description="Compute weighted average total_revenue per unit by region.",
            tool="calculator",
            dependencies=["task_2"],
            expected_output="Revenue per unit by region",
        ),
        TaskItem(
            id="task_4",
            name="Generate Executive Report",
            description="Compile Markdown report.",
            tool="report_generation",
            dependencies=["task_3"],
            expected_output="Report",
        ),
    ]
    approved = {
        "version": 1,
        "hash": compute_plan_hash(tasks),
        "workflow_name": "Text-Driven Multi-Metric",
        "objective": "Aggregate total_revenue and units_sold by region and compute revenue per unit",
        "tasks": [t.model_dump() for t in tasks],
    }

    app = create_app(gemini_client=MockSuccessGeminiClient())
    client = TestClient(app)
    res = client.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_text",
            "user_id": "u1",
            "original_request": approved["objective"],
            "approved_plan": approved,
            "file_path": str(SAMPLE_CSV),
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["execution_status"] == "Completed"
    kpis = body["task_results"][2]["outputData"]["kpis"]
    assert kpis["weighted_avg_unit_value"] == 85.82
    assert kpis["total_total_revenue"] == 25487.8
    assert kpis["total_units_sold"] == 297


def test_plan_driven_hr_domain_and_explicit_errors_for_invalid_columns_or_ops():
    """Verify multi-domain (HR) plan-driven execution AND explicit rejection without silent substitution."""
    from app.schemas import DerivedMetricSpec, TaskParameters

    hr_csv = Path(__file__).resolve().parent.parent.parent / "sample-data" / "operations-hr-sample.csv"
    assert hr_csv.exists(), f"Missing HR sample CSV at {hr_csv}"

    # 1. Valid HR multi-metric + derived ratio (bonus / salary) by department
    hr_tasks = [
        TaskItem(
            id="task_1",
            name="Aggregate Salary and Bonus by Department",
            description="Sum and average salary and bonus grouped by department.",
            tool="csv_analysis",
            dependencies=[],
            expected_output="Department breakdown",
            parameters=TaskParameters(
                metrics=["salary", "bonus"],
                group_by=["department"],
                operations=["sum", "mean"],
            ),
        ),
        TaskItem(
            id="task_2",
            name="Calculate Bonus-to-Salary Ratio",
            description="Compute bonus to salary ratio per department.",
            tool="calculator",
            dependencies=["task_1"],
            expected_output="Bonus ratio by department",
            parameters=TaskParameters(
                metrics=["salary", "bonus"],
                group_by=["department"],
                derived_metrics=[
                    DerivedMetricSpec(
                        name="bonus_to_salary_ratio",
                        operation="ratio",
                        numerator="bonus",
                        denominator="salary",
                    )
                ],
            ),
        ),
        TaskItem(
            id="task_3",
            name="Generate HR Report",
            description="Compile Markdown report.",
            tool="report_generation",
            dependencies=["task_2"],
            expected_output="HR Markdown report",
        ),
    ]
    hr_approved = {
        "version": 1,
        "hash": compute_plan_hash(hr_tasks),
        "workflow_name": "HR Compensation Audit",
        "objective": "Aggregate salary and bonus by department and compute bonus/salary ratio.",
        "tasks": [t.model_dump() for t in hr_tasks],
    }

    app = create_app(gemini_client=MockSuccessGeminiClient())
    client = TestClient(app)
    res_hr = client.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_hr_plan",
            "user_id": "u1",
            "original_request": hr_approved["objective"],
            "approved_plan": hr_approved,
            "file_path": str(hr_csv),
        },
    )
    assert res_hr.status_code == 200
    hr_body = res_hr.json()
    assert hr_body["execution_status"] == "Completed"
    assert hr_body["validation_results"]["isValid"] is True
    assert "bonus_to_salary_ratio" in hr_body["final_report"]["markdownContent"]
    assert "Engineering" in hr_body["final_report"]["markdownContent"]

    # 2. Missing column in plan MUST raise explicit error instead of substituting another column
    bad_col_tasks = [
        TaskItem(
            id="task_1",
            name="Aggregate Missing Profit Column",
            description="Try aggregating non_existent_profit by department.",
            tool="csv_analysis",
            dependencies=[],
            expected_output="Error",
            parameters=TaskParameters(metrics=["non_existent_profit"], group_by=["department"]),
        )
    ]
    bad_col_res = client.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_bad_col",
            "user_id": "u1",
            "original_request": "Aggregate non_existent_profit",
            "approved_plan": {
                "version": 1,
                "hash": compute_plan_hash(bad_col_tasks),
                "tasks": [t.model_dump() for t in bad_col_tasks],
            },
            "file_path": str(hr_csv),
        },
    )
    assert bad_col_res.status_code == 200
    assert bad_col_res.json()["execution_status"] == "Failed"
    assert "non_existent_profit" in bad_col_res.json()["error_details"]["message"]

    # 3. Unsupported operation MUST raise explicit error
    bad_op_tasks = [
        TaskItem(
            id="task_1",
            name="Unsupported Forecast",
            description="Run unsupported regression.",
            tool="calculator",
            dependencies=[],
            expected_output="Error",
            parameters=TaskParameters(metrics=["salary"], operations=["linear_regression"]),
        )
    ]
    bad_op_res = client.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_bad_op",
            "user_id": "u1",
            "original_request": "Run unsupported regression",
            "approved_plan": {
                "version": 1,
                "hash": compute_plan_hash(bad_op_tasks),
                "tasks": [t.model_dump() for t in bad_op_tasks],
            },
            "file_path": str(hr_csv),
        },
    )
    assert bad_op_res.status_code == 200
    assert bad_op_res.json()["execution_status"] == "Failed"
    assert "linear_regression" in bad_op_res.json()["error_details"]["message"]


def test_iqr_outlier_identifiers_and_bounds_across_domains():
    """Verify IQR outliers report exact business row identifiers, values, and bounds in any domain."""
    from app.schemas import TaskParameters

    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    logistics_csv = temp_dir / "logistics_outliers.csv"
    logistics_csv.write_text(
        "shipment_id,warehouse,delay_hours\n"
        "SHP-101,North,1\n"
        "SHP-102,North,2\n"
        "SHP-103,South,1\n"
        "SHP-104,South,2\n"
        "SHP-105,West,1\n"
        "SHP-999,West,48\n",
        encoding="utf-8",
    )

    try:
        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)

        # 1. Sales CSV outlier (ORD-1006, units_sold=80)
        sales_tasks = [
            TaskItem(
                id="task_1",
                name="Detect Unit Outliers",
                description="Analyze units_sold for IQR anomalies.",
                tool="csv_analysis",
                dependencies=[],
                expected_output="Outliers with order_id",
                parameters=TaskParameters(metrics=["units_sold"], group_by=["region"], operations=["outliers"]),
            ),
            TaskItem(
                id="task_2",
                name="Generate Outlier Report",
                description="Compile report.",
                tool="report_generation",
                dependencies=["task_1"],
                expected_output="Markdown report",
            ),
        ]
        res_sales = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_iqr_sales",
                "user_id": "u1",
                "original_request": "Detect units_sold IQR anomalies",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(sales_tasks),
                    "tasks": [t.model_dump() for t in sales_tasks],
                },
                "file_path": str(SAMPLE_CSV),
            },
        )
        assert res_sales.status_code == 200
        sales_anoms = res_sales.json()["task_results"][0]["outputData"]["anomalies"]
        iqr_units = next(a for a in sales_anoms if a["type"] == "iqr_outliers" and a["column"] == "units_sold")
        assert iqr_units["identifier_column"] == "order_id"
        assert any(o["row_identifier"] == "ORD-1006" and o["value"] == 80.0 for o in iqr_units["outliers"])
        assert "order_id=ORD-1006" in res_sales.json()["final_report"]["markdownContent"]

        # 2. Logistics CSV outlier (SHP-999, delay_hours=48)
        log_tasks = [
            TaskItem(
                id="task_1",
                name="Detect Delay Outliers",
                description="Analyze delay_hours by warehouse for IQR anomalies.",
                tool="csv_analysis",
                dependencies=[],
                expected_output="Outliers with shipment_id",
                parameters=TaskParameters(metrics=["delay_hours"], group_by=["warehouse"], operations=["outliers"]),
            ),
            TaskItem(
                id="task_2",
                name="Generate Logistics Report",
                description="Compile report.",
                tool="report_generation",
                dependencies=["task_1"],
                expected_output="Markdown report",
            ),
        ]
        res_log = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_iqr_log",
                "user_id": "u1",
                "original_request": "Detect delay_hours outliers",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(log_tasks),
                    "tasks": [t.model_dump() for t in log_tasks],
                },
                "file_path": str(logistics_csv),
            },
        )
        assert res_log.status_code == 200
        log_anoms = res_log.json()["task_results"][0]["outputData"]["anomalies"]
        iqr_delay = next(a for a in log_anoms if a["type"] == "iqr_outliers" and a["column"] == "delay_hours")
        assert iqr_delay["identifier_column"] == "shipment_id"
        assert iqr_delay["outliers"][0]["row_identifier"] == "SHP-999"
        assert iqr_delay["outliers"][0]["value"] == 48.0
        assert "shipment_id=SHP-999" in res_log.json()["final_report"]["markdownContent"]
    finally:
        if logistics_csv.exists():
            logistics_csv.unlink()


def test_requested_vs_complementary_metrics_and_report_focus():
    """Ensure requested metrics/dimensions stay separated from complementary metrics and do not pollute breakdown tables."""
    from app.schemas import TaskParameters

    hr_csv = Path(__file__).resolve().parent.parent.parent / "sample-data" / "operations-hr-sample.csv"
    tasks = [
        TaskItem(
            id="task_1",
            name="Analyze Salary by Department",
            description="Sum and mean of salary grouped by department.",
            tool="csv_analysis",
            dependencies=[],
            expected_output="Salary by department",
            parameters=TaskParameters(metrics=["salary"], group_by=["department"], operations=["sum", "mean"]),
        ),
        TaskItem(
            id="task_2",
            name="Inspect Global Tenure Stats",
            description="Global summary of tenure_years without grouping.",
            tool="csv_analysis",
            dependencies=["task_1"],
            expected_output="Global tenure summary",
            parameters=TaskParameters(metrics=["tenure_years"], group_by=[], operations=["mean"]),
        ),
        TaskItem(
            id="task_3",
            name="Calculate Salary KPIs",
            description="Compute requested salary totals.",
            tool="calculator",
            dependencies=["task_2"],
            expected_output="Salary KPIs",
            parameters=TaskParameters(metrics=["salary"], group_by=["department"]),
        ),
        TaskItem(
            id="task_4",
            name="Generate Focused Report",
            description="Compile focused report.",
            tool="report_generation",
            dependencies=["task_3"],
            expected_output="Focused Markdown report",
            parameters=TaskParameters(metrics=["salary"], group_by=["department"]),
        ),
    ]

    app = create_app(gemini_client=MockSuccessGeminiClient())
    client = TestClient(app)
    res = client.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_separation",
            "user_id": "u1",
            "original_request": "Analyze salary by department and inspect tenure globally",
            "approved_plan": {
                "version": 1,
                "hash": compute_plan_hash(tasks),
                "tasks": [t.model_dump() for t in tasks],
            },
            "file_path": str(hr_csv),
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["execution_status"] == "Completed"

    # Task 1 requested ONLY salary; unrequested bonus MUST NOT be analyzed automatically
    t1_out = body["task_results"][0]["outputData"]
    assert list(t1_out["requested_summary"].keys()) == ["salary"]
    assert t1_out["complementary_summary"] == {}

    # Calculator distinguishes requested_kpis vs complementary_kpis
    t3_out = body["task_results"][2]["outputData"]
    assert "total_salary" in t3_out["requested_kpis"]
    assert "total_records" in t3_out["complementary_kpis"]

    # Report Section 3 ("By department") includes ONLY salary, and unrequested bonus is absent from the report
    md = body["final_report"]["markdownContent"]
    assert "### By `department`" in md
    dept_section = md.split("### By `department`")[1].split("## 4.")[0]
    assert "salary (Sum)" in dept_section
    assert "tenure_years (Sum)" not in dept_section
    assert "bonus (Sum)" not in dept_section
    assert "Complementary Dataset Metrics" not in md


def test_only_explicit_dimensions_and_distinct_record_vs_metric_share_labels():
    """
    Verify:
    1. Unrequested dimensions (e.g. job_title) are NEVER auto-added when the plan uses parameters
       and requests only department and region (even if an ungrouped outlier task runs first).
    2. Record/headcount share (%) and metric-total share (%) are clearly distinguished in KPIs & Markdown.
    """
    from app.schemas import TaskParameters

    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    hr_csv = temp_dir / "hr_explicit_dims_shares.csv"
    # Total rows = 5. Engineering has 1/5 records = 20.00%, but 5/14 performance_score = 35.71%
    hr_csv.write_text(
        "employee_id,department,region,job_title,performance_score\n"
        "E-1,Engineering,Europe,Staff Engineer,5.0\n"
        "E-2,Sales,Europe,Account Exec,3.0\n"
        "E-3,Sales,North America,Account Exec,2.0\n"
        "E-4,Support,North America,Support Agent,2.0\n"
        "E-5,Support,Asia Pacific,Support Agent,2.0\n",
        encoding="utf-8",
    )

    try:
        tasks = [
            TaskItem(
                id="task_1",
                name="Check Global Performance Outliers",
                description="Inspect performance_score for IQR outliers across all employees.",
                tool="csv_analysis",
                dependencies=[],
                expected_output="Global outlier check",
                parameters=TaskParameters(metrics=["performance_score"], group_by=[], operations=["outliers"]),
            ),
            TaskItem(
                id="task_2",
                name="Compare Performance by Department and Region",
                description="Aggregate performance_score grouped only by department and region.",
                tool="csv_analysis",
                dependencies=["task_1"],
                expected_output="Department and region breakdown",
                parameters=TaskParameters(
                    metrics=["performance_score"],
                    group_by=["department", "region"],
                    operations=["sum", "mean"],
                ),
            ),
            TaskItem(
                id="task_3",
                name="Compute Departmental & Regional Shares",
                description="Compute record shares and total performance_score shares.",
                tool="calculator",
                dependencies=["task_2"],
                expected_output="KPI shares",
                parameters=TaskParameters(
                    metrics=["performance_score"],
                    group_by=["department", "region"],
                    operations=["share_percent"],
                ),
            ),
            TaskItem(
                id="task_4",
                name="Generate Focused HR Report",
                description="Compile final report.",
                tool="report_generation",
                dependencies=["task_3"],
                expected_output="Focused Markdown report",
                parameters=TaskParameters(metrics=["performance_score"], group_by=["department", "region"]),
            ),
        ]

        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)
        res = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_hr_dims_shares",
                "user_id": "u1",
                "original_request": "Compare performance_score by department and region",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(tasks),
                    "tasks": [t.model_dump() for t in tasks],
                },
                "file_path": str(hr_csv),
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["execution_status"] == "Completed"
        assert body["validation_results"]["isValid"] is True

        # 1. job_title MUST NOT appear in breakdowns, tables, or Markdown report
        t2_breakdowns = body["task_results"][1]["outputData"]["multi_metric_breakdowns"]
        assert list(t2_breakdowns.keys()) == ["department", "region"]
        assert "job_title" not in t2_breakdowns

        table_dims = [tbl["dimension"] for tbl in body["final_report"]["tables"]]
        assert table_dims == ["department", "region"]

        md = body["final_report"]["markdownContent"]
        assert "### By `department`" in md
        assert "### By `region`" in md
        assert "By `job_title`" not in md
        assert "By job_title" not in md

        # 2. KPI category_shares & Markdown distinguish Records Share (%) vs Share of Total performance_score (%)
        dept_shares = {
            item["group"]: item
            for item in body["task_results"][2]["outputData"]["kpis"]["category_shares"]["department"]
        }
        eng = dept_shares["Engineering"]
        assert eng["record_count"] == 1
        assert eng["record_share_percent"] == 20.0
        assert eng["metric"] == "performance_score"
        assert eng["metric_share_percent"] == 35.71
        assert "share_percent" not in eng

        assert "Records Share (%)" in md
        assert "Share of Total performance_score (%)" in md
        assert "| Engineering | 1 | 20.00% | 5.00 | 5.00 | 35.71% |" in md
    finally:
        if hr_csv.exists():
            hr_csv.unlink()


def test_identifier_in_metrics_with_count_succeeds_while_sum_still_rejects():
    """
    When Planner puts an identifier (e.g. employee_id) in metrics alongside operations=['count'],
    execution must succeed without summing/failing on the string ID; numeric ops (sum) without count still fail.
    """
    from app.schemas import TaskParameters

    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    hr_csv = temp_dir / "hr_count_id_metric.csv"
    hr_csv.write_text(
        "employee_id,department,region,job_title,salary,annual_bonus,tenure_years,performance_score\n"
        "E-1,Engineering,Europe,Staff Engineer,90000,10000,5,4.8\n"
        "E-2,Engineering,North America,Backend Engineer,80000,8000,4,4.5\n"
        "E-3,Sales,Europe,Account Exec,60000,5000,2,3.9\n"
        "E-4,Support,Asia Pacific,Support Agent,50000,3000,1,3.5\n"
        "E-5,Engineering,Europe,Principal Eng,250000,50000,8,4.9\n",
        encoding="utf-8",
    )

    try:
        tasks = [
            TaskItem(
                id="task_1",
                name="Data Quality Inspection",
                description="Inspect missing values and duplicate employee_ids.",
                tool="csv_inspection",
                dependencies=[],
                expected_output="Schema and duplicates",
                parameters=TaskParameters(
                    columns=["employee_id", "department", "job_title", "region", "salary"],
                    operations=["inspect", "missing_values", "duplicates"],
                ),
            ),
            TaskItem(
                id="task_2",
                name="Compensation and Experience Summary",
                description="Summarize salary, annual_bonus, tenure_years, and performance_score.",
                tool="csv_analysis",
                dependencies=["task_1"],
                expected_output="Global summary",
                parameters=TaskParameters(
                    columns=["salary", "annual_bonus", "tenure_years", "performance_score"],
                    metrics=["salary", "annual_bonus", "tenure_years", "performance_score"],
                    group_by=[],
                    operations=["sum", "mean", "median", "min", "max", "count"],
                ),
            ),
            TaskItem(
                id="task_3",
                name="Department and Region Comparisons",
                description="Compare salary, performance_score, and employee counts by department and region.",
                tool="csv_analysis",
                dependencies=["task_1"],
                expected_output="Department and region breakdown",
                parameters=TaskParameters(
                    columns=["department", "region", "salary", "performance_score", "employee_id"],
                    metrics=["salary", "performance_score", "employee_id"],
                    group_by=["department", "region"],
                    operations=["sum", "mean", "count"],
                ),
            ),
            TaskItem(
                id="task_4",
                name="Outlier Detection",
                description="Detect IQR outliers for salary and annual_bonus.",
                tool="csv_analysis",
                dependencies=["task_1"],
                expected_output="IQR outliers with employee_id",
                parameters=TaskParameters(
                    columns=["employee_id", "salary", "annual_bonus"],
                    metrics=["salary", "annual_bonus"],
                    group_by=[],
                    operations=["outliers"],
                ),
            ),
            TaskItem(
                id="task_5",
                name="Report Generation",
                description="Compile final report.",
                tool="report_generation",
                dependencies=["task_1", "task_2", "task_3", "task_4"],
                expected_output="Markdown report",
                parameters=TaskParameters(),
            ),
        ]

        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)
        res = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_count_id_ok",
                "user_id": "u1",
                "original_request": "Compare salary and employee count by department and region",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(tasks),
                    "tasks": [t.model_dump() for t in tasks],
                },
                "file_path": str(hr_csv),
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["execution_status"] == "Completed"
        assert body["validation_results"]["isValid"] is True

        md = body["final_report"]["markdownContent"]
        assert "### By `department`" in md
        assert "### By `region`" in md
        assert "By `job_title`" not in md
        assert "employee_id=E-5" in md

        # Without "count", summing a non-numeric employee_id MUST still fail explicitly
        bad_tasks = [
            TaskItem(
                id="task_1",
                name="Invalid Numeric Sum on ID",
                description="Try summing employee_id.",
                tool="csv_analysis",
                dependencies=[],
                expected_output="Error",
                parameters=TaskParameters(metrics=["employee_id"], operations=["sum"]),
            )
        ]
        bad_res = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_bad_id_sum",
                "user_id": "u1",
                "original_request": "Sum employee_id",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(bad_tasks),
                    "tasks": [t.model_dump() for t in bad_tasks],
                },
                "file_path": str(hr_csv),
            },
        )
        assert bad_res.status_code == 200
        assert bad_res.json()["execution_status"] == "Failed"
        assert "employee_id" in bad_res.json()["error_details"]["message"]
    finally:
        if hr_csv.exists():
            hr_csv.unlink()


def test_missing_values_non_null_denominators_and_paired_ratios():
    """
    Verify missing values never dilute calculator means with row_count denominators
    and paired ratios exclude rows missing either numerator or denominator.
    """
    from app.schemas import DerivedMetricSpec, TaskParameters

    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    csv_path = temp_dir / "finance_missing_ratios.csv"
    csv_path.write_text(
        "invoice_id,region,amount,weight\n"
        "INV-1,North,100,10\n"
        "INV-2,North,200,20\n"
        "INV-3,North,,50\n"
        "INV-4,South,300,\n",
        encoding="utf-8",
    )
    try:
        tasks = [
            TaskItem(
                id="task_1",
                name="Analyze Amount and Weight",
                description="Summarize amount and compute amount/weight ratio.",
                tool="csv_analysis",
                dependencies=[],
                expected_output="Numeric summary",
                parameters=TaskParameters(metrics=["amount", "weight"], group_by=["region"]),
            ),
            TaskItem(
                id="task_2",
                name="Compute Paired Ratio",
                description="Calculate amount per unit weight.",
                tool="calculator",
                dependencies=["task_1"],
                expected_output="KPIs and paired ratio",
                parameters=TaskParameters(
                    metrics=["amount", "weight"],
                    group_by=["region"],
                    derived_metrics=[
                        DerivedMetricSpec(
                            name="amount_per_weight",
                            operation="ratio",
                            numerator="amount",
                            denominator="weight",
                        )
                    ],
                ),
            ),
            TaskItem(
                id="task_3",
                name="Report",
                description="Generate Markdown report.",
                tool="report_generation",
                dependencies=["task_2"],
                expected_output="Markdown report",
            ),
        ]
        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)
        res = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_missing_math",
                "user_id": "u1",
                "original_request": "Compute mean amount and amount_per_weight by region",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(tasks),
                    "tasks": [t.model_dump() for t in tasks],
                },
                "file_path": str(csv_path),
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["execution_status"] == "Completed"
        assert body["validation_results"]["isValid"] is True

        calc_out = body["task_results"][1]["outputData"]
        # Global amount has 3 non-null entries summing to 600 -> mean = 200.0 (NOT 600/4 = 150.0)
        assert calc_out["metric_totals"]["amount"]["non_null_count"] == 3
        assert calc_out["metric_totals"]["amount"]["missing_count"] == 1
        assert calc_out["metric_totals"]["amount"]["mean"] == 200.0
        assert calc_out["kpis"]["average_amount_per_record"] == 200.0

        # Paired ratio excludes INV-3 (null amount, weight=50) & INV-4 (amount=300, null weight):
        # paired global = (100+200)/(10+20) = 10.0
        assert calc_out["kpis"]["amount_per_weight"] == 10.0
        assert calc_out["derived_results"]["amount_per_weight"]["warnings"]
    finally:
        if csv_path.exists():
            csv_path.unlink()


def test_sorting_asc_nulls_last_limit_and_untruncated_reconciliation():
    """
    Verify ascending mean ranking puts lowest mean first, keeps all-null groups last,
    and Top-N limit still passes aggregation_reconciliation with full-dataset share denominators.
    """
    from app.schemas import TaskParameters

    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    csv_path = temp_dir / "ranking_limit.csv"
    csv_path.write_text(
        "deal_id,segment,revenue\n"
        "D-1,High,500\n"
        "D-2,Mid,200\n"
        "D-3,Low,50\n"
        "D-4,EmptySegment,\n",
        encoding="utf-8",
    )
    try:
        # Part 1: Ascending sort with NO limit keeps EmptySegment (None mean) LAST, not before 50.0
        all_tasks = [
            TaskItem(
                id="task_1",
                name="Rank Segments by Mean Revenue Asc",
                description="Rank segments ascending by average revenue.",
                tool="csv_analysis",
                dependencies=[],
                expected_output="Sorted segments",
                parameters=TaskParameters(
                    metrics=["revenue"],
                    group_by=["segment"],
                    operations=["sum", "mean"],
                    sort_by="revenue",
                    sort_stat="mean",
                    sort_order="asc",
                ),
            )
        ]
        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)
        res_all = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_sort_all",
                "user_id": "u1",
                "original_request": "Rank segments by ascending mean revenue",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(all_tasks),
                    "tasks": [t.model_dump() for t in all_tasks],
                },
                "file_path": str(csv_path),
            },
        )
        assert res_all.status_code == 200
        rows_all = res_all.json()["task_results"][0]["outputData"]["multi_metric_breakdowns"]["segment"]
        assert [r["group"] for r in rows_all] == ["Low", "Mid", "High", "EmptySegment"]
        assert rows_all[-1]["metrics"]["revenue"]["mean"] is None

        # Part 2: Descending top-2 limit still reconciles total_revenue = 750 and preserves full denominators
        top_tasks = [
            TaskItem(
                id="task_1",
                name="Top 2 Segments by Revenue",
                description="Select top 2 segments by sum of revenue.",
                tool="csv_analysis",
                dependencies=[],
                expected_output="Top 2 segments",
                parameters=TaskParameters(
                    metrics=["revenue"],
                    group_by=["segment"],
                    operations=["sum", "mean"],
                    sort_by="revenue",
                    sort_stat="sum",
                    sort_order="desc",
                    limit=2,
                ),
            ),
            TaskItem(
                id="task_2",
                name="Calculate KPIs",
                description="Compute shares.",
                tool="calculator",
                dependencies=["task_1"],
                expected_output="KPI shares",
                parameters=TaskParameters(metrics=["revenue"], group_by=["segment"]),
            ),
            TaskItem(
                id="task_3",
                name="Generate Top-2 Report",
                description="Generate report.",
                tool="report_generation",
                dependencies=["task_2"],
                expected_output="Markdown report",
            ),
        ]
        res_top = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_sort_top2",
                "user_id": "u1",
                "original_request": "Top 2 segments by revenue",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(top_tasks),
                    "tasks": [t.model_dump() for t in top_tasks],
                },
                "file_path": str(csv_path),
            },
        )
        assert res_top.status_code == 200
        top_body = res_top.json()
        assert top_body["execution_status"] == "Completed"
        assert top_body["validation_results"]["isValid"] is True

        top_shares = top_body["task_results"][1]["outputData"]["kpis"]["category_shares"]["segment"]
        assert [s["group"] for s in top_shares] == ["High", "Mid"]
        # High is 500/750 = 66.67% of total filtered revenue, NOT 500/700
        assert top_shares[0]["metric_share_percent"] == 66.67
        assert "showing top 2 of 4 groups" in top_body["final_report"]["markdownContent"]
    finally:
        if csv_path.exists():
            csv_path.unlink()


def test_filters_and_multi_column_group_combinations():
    """Verify read-only plan filters and multi-column group_combinations execute accurately end-to-end."""
    from app.schemas import FilterCondition, TaskParameters

    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    csv_path = temp_dir / "filtered_multidim.csv"
    csv_path.write_text(
        "order_id,status,region,category,revenue\n"
        "O-1,paid,Europe,SaaS,100\n"
        "O-2,paid,Europe,SaaS,200\n"
        "O-3,paid,Asia,Cloud,50\n"
        "O-4,refunded,Europe,SaaS,999\n",
        encoding="utf-8",
    )
    try:
        tasks = [
            TaskItem(
                id="task_1",
                name="Analyze Paid Orders by Region and Category",
                description="Filter status=paid and group by (region, category).",
                tool="csv_analysis",
                dependencies=[],
                expected_output="Combined breakdown",
                parameters=TaskParameters(
                    metrics=["revenue"],
                    group_combinations=[["region", "category"]],
                    filters=[FilterCondition(column="status", operator="eq", value="paid")],
                    operations=["sum", "mean"],
                ),
            ),
            TaskItem(
                id="task_2",
                name="Compute Paid KPIs",
                description="Calculate totals on filtered paid dataset.",
                tool="calculator",
                dependencies=["task_1"],
                expected_output="KPIs",
                parameters=TaskParameters(
                    metrics=["revenue"],
                    group_combinations=[["region", "category"]],
                ),
            ),
            TaskItem(
                id="task_3",
                name="Generate Filtered Report",
                description="Compile report.",
                tool="report_generation",
                dependencies=["task_2"],
                expected_output="Markdown report",
            ),
        ]
        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)
        res = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_filter_combo",
                "user_id": "u1",
                "original_request": "Total paid revenue by region and category",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(tasks),
                    "tasks": [t.model_dump() for t in tasks],
                },
                "file_path": str(csv_path),
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["execution_status"] == "Completed"
        assert body["validation_results"]["isValid"] is True
        # Refunded 999 excluded
        assert body["task_results"][1]["outputData"]["kpis"]["total_revenue"] == 350.0
        assert body["task_results"][1]["outputData"]["kpis"]["total_records"] == 3
        combos = body["task_results"][0]["outputData"]["multi_metric_breakdowns"]["region × category"]
        assert [(c["group"], c["metrics"]["revenue"]["sum"]) for c in combos] == [
            ("Europe | SaaS", 300.0),
            ("Asia | Cloud", 50.0),
        ]
        md = body["final_report"]["markdownContent"]
        assert "### By `region × category`" in md
        assert "Active plan filters" in md
    finally:
        if csv_path.exists():
            csv_path.unlink()


def test_numeric_duplicate_ids_dirty_numbers_outliers_and_synthesis_isolation():
    """
    Verify:
    1. Exact duplicate rows vs numeric business ID duplicates are tracked distinctly.
    2. Corrupt non-numeric entries in numeric-like columns are flagged under Data Quality Issues without crashing.
    3. Statistical IQR outliers appear under Statistical Observations & statistical_outlier_review without failing discrepancies.
    4. LLM synthesis failure falls back cleanly to deterministic summary without failing execution.
    """
    from app.schemas import TaskParameters

    class SynthesisCrashGeminiClient(MockSuccessGeminiClient):
        def synthesize_findings(self, objective, verified_metrics):
            raise RuntimeError("Simulated LLM outage during qualitative synthesis")

    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    csv_path = temp_dir / "support_quality_vs_outliers.csv"
    # ticket_id 101 appears twice on identical rows (exact dup = 1), AND ticket_id 102 appears twice with different hours
    csv_path.write_text(
        "ticket_id,team,resolution_hours\n"
        "101,Alpha,2\n"
        "101,Alpha,2\n"
        "102,Alpha,3\n"
        "102,Beta,4\n"
        "103,Beta,3\n"
        "104,Beta,corrupt_val\n"
        "105,Beta,45\n",
        encoding="utf-8",
    )
    try:
        tasks = [
            TaskItem(
                id="task_1",
                name="Inspect Ticket Duplicates",
                description="Inspect duplicate rows and ticket_id duplicates.",
                tool="csv_inspection",
                dependencies=[],
                expected_output="Duplicates",
                parameters=TaskParameters(operations=["inspect", "missing_values", "duplicates"]),
            ),
            TaskItem(
                id="task_2",
                name="Analyze Resolution Hours",
                description="Summarize resolution_hours by team and check outliers.",
                tool="csv_analysis",
                dependencies=["task_1"],
                expected_output="Summary and anomalies",
                parameters=TaskParameters(
                    metrics=["resolution_hours"],
                    group_by=["team"],
                    operations=["sum", "mean", "outliers"],
                ),
            ),
            TaskItem(
                id="task_3",
                name="Generate Support Report",
                description="Compile report.",
                tool="report_generation",
                dependencies=["task_2"],
                expected_output="Markdown report",
            ),
        ]
        app = create_app(gemini_client=SynthesisCrashGeminiClient())
        client = TestClient(app)
        res = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_quality_outlier_sep",
                "user_id": "u1",
                "original_request": "Audit support tickets and resolution hours",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(tasks),
                    "tasks": [t.model_dump() for t in tasks],
                },
                "file_path": str(csv_path),
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["execution_status"] == "Completed"

        insp = body["task_results"][0]["outputData"]
        assert insp["duplicate_rows"] == 1
        assert insp["duplicate_identifiers"]["ticket_id"]["duplicate_count"] == 2
        assert set(insp["duplicate_identifiers"]["ticket_id"]["duplicate_values"]) == {"101", "102"}

        # Check validation separation: invalid_numeric_values is in discrepancies; iqr_outliers is NOT
        discrepancies = body["validation_results"]["discrepancies"]
        assert any("invalid_numeric_values" in d for d in discrepancies)
        assert not any("iqr_outliers" in d for d in discrepancies)
        stat_check = next(
            c for c in body["validation_results"]["checksPerformed"]
            if c["checkName"] == "statistical_outlier_review"
        )
        assert stat_check["passed"] is True

        md = body["final_report"]["markdownContent"]
        assert "Invalid non-numeric entries" in md
        assert "corrupt_val" in md
        assert "Statistical outliers (IQR)" in md
        assert "Deterministic Executive Summary" in md
    finally:
        if csv_path.exists():
            csv_path.unlink()


def test_mixed_numeric_breakdowns_and_categorical_status_distribution_in_report():
    """
    Ensure a plan mixing metric-based group_by (e.g. total_revenue by region) and a count-only
    categorical distribution (e.g. order counts by status with metrics=[]) renders BOTH tables in Section 3.
    """
    from app.schemas import TaskParameters

    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    csv_path = temp_dir / "mixed_num_cat_report.csv"
    csv_path.write_text(
        "order_id,region,status,total_revenue\n"
        "O-1,North America,Completed,100\n"
        "O-2,North America,Completed,200\n"
        "O-3,Europe,Cancelled,50\n"
        "O-4,Europe,Returned,25\n",
        encoding="utf-8",
    )
    try:
        tasks = [
            TaskItem(
                id="task_1",
                name="Regional Revenue",
                description="Calculate total_revenue by region.",
                tool="csv_analysis",
                dependencies=[],
                expected_output="Revenue by region",
                parameters=TaskParameters(metrics=["total_revenue"], group_by=["region"], operations=["sum", "mean"]),
            ),
            TaskItem(
                id="task_2",
                name="Order Status Distribution",
                description="Analyze order status distribution by status.",
                tool="csv_analysis",
                dependencies=[],
                expected_output="Count and distribution of orders grouped by status",
                parameters=TaskParameters(metrics=[], group_by=["status"], operations=[]),
            ),
            TaskItem(
                id="task_3",
                name="Generate Report",
                description="Compile final report.",
                tool="report_generation",
                dependencies=["task_1", "task_2"],
                expected_output="Markdown report",
            ),
        ]
        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)
        res = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_mixed_num_cat",
                "user_id": "u1",
                "original_request": "Compare revenue by region and order status distribution",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(tasks),
                    "tasks": [t.model_dump() for t in tasks],
                },
                "file_path": str(csv_path),
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["execution_status"] == "Completed"
        assert body["validation_results"]["isValid"] is True

        md = body["final_report"]["markdownContent"]
        assert "### By `region`" in md
        assert "### By `status`" in md
        assert "| Completed | 2 | 50.00% |" in md
        assert "| Cancelled | 1 | 25.00% |" in md
        assert [t["dimension"] for t in body["final_report"]["tables"]] == ["region", "status"]
    finally:
        if csv_path.exists():
            csv_path.unlink()


def test_task_scoped_filter_never_corrupts_global_unfiltered_analysis_or_outliers():
    """
    Ensure that when one subtask applies a narrow filter (e.g. shipping_days < 0) in an otherwise
    unfiltered multi-task plan, that filter stays scoped to the subtask and NEVER wipes out
    global summaries, breakdowns, categorical counts, or IQR bounds across the full dataset.
    """
    from app.schemas import FilterCondition, TaskParameters

    temp_dir = Path(__file__).resolve().parent.parent / "temp"
    temp_dir.mkdir(exist_ok=True)
    csv_path = temp_dir / "scoped_filter_isolation.csv"
    csv_path.write_text(
        "order_id,region,status,total_revenue,shipping_days,discount_percent\n"
        "ORD-1,North America,Completed,100,2,0\n"
        "ORD-2,Europe,Completed,120,3,5\n"
        "ORD-3,Europe,Cancelled,110,4,10\n"
        "ORD-4,Asia Pacific,Completed,130,3,5\n"
        "ORD-5,Middle East,Returned,115,5,80\n"
        "ORD-6,Asia Pacific,Completed,253.65,-2,5\n"
        "ORD-7,North America,Completed,5000,4,0\n",
        encoding="utf-8",
    )
    try:
        tasks = [
            TaskItem(
                id="task_1",
                name="Inspect Structure",
                description="Inspect full dataset.",
                tool="csv_inspection",
                dependencies=[],
                expected_output="Inspection",
                parameters=TaskParameters(operations=["inspect", "missing_values", "duplicates"]),
            ),
            TaskItem(
                id="task_2",
                name="Global Summary",
                description="Summarize total_revenue and shipping_days.",
                tool="csv_analysis",
                dependencies=["task_1"],
                expected_output="Summary",
                parameters=TaskParameters(
                    metrics=["total_revenue", "shipping_days"],
                    group_by=[],
                    operations=["sum", "mean"],
                ),
            ),
            TaskItem(
                id="task_3",
                name="Regional Breakdown",
                description="Aggregate total_revenue by region.",
                tool="csv_analysis",
                dependencies=["task_1"],
                expected_output="Region breakdown",
                parameters=TaskParameters(metrics=["total_revenue"], group_by=["region"], operations=["sum", "mean"]),
            ),
            TaskItem(
                id="task_4",
                name="Status Distribution",
                description="Count orders by status.",
                tool="csv_analysis",
                dependencies=["task_1"],
                expected_output="Status counts",
                parameters=TaskParameters(metrics=[], group_by=["status"], operations=["count"]),
            ),
            TaskItem(
                id="task_5",
                name="Global Outlier Check",
                description="Detect IQR outliers for total_revenue and discount_percent.",
                tool="csv_analysis",
                dependencies=["task_1"],
                expected_output="IQR outliers",
                parameters=TaskParameters(
                    metrics=["total_revenue", "discount_percent"],
                    group_by=[],
                    operations=["outliers"],
                ),
            ),
            TaskItem(
                id="task_6",
                name="Scoped Negative Shipping Check",
                description="Flag records with shipping_days < 0.",
                tool="csv_analysis",
                dependencies=["task_1"],
                expected_output="Filtered subset",
                parameters=TaskParameters(
                    metrics=["shipping_days"],
                    group_by=[],
                    operations=["outliers"],
                    filters=[FilterCondition(column="shipping_days", operator="lt", value=0)],
                ),
            ),
            TaskItem(
                id="task_7",
                name="Generate Report",
                description="Compile full executive report.",
                tool="report_generation",
                dependencies=["task_1", "task_2", "task_3", "task_4", "task_5", "task_6"],
                expected_output="Full Markdown report",
            ),
        ]
        app = create_app(gemini_client=MockSuccessGeminiClient())
        client = TestClient(app)
        res = client.post(
            "/ai/execute",
            json={
                "workflow_id": "wf_scoped_isolation",
                "user_id": "u1",
                "original_request": "Full analysis plus flag negative shipping days",
                "approved_plan": {
                    "version": 1,
                    "hash": compute_plan_hash(tasks),
                    "tasks": [t.model_dump() for t in tasks],
                },
                "file_path": str(csv_path),
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["execution_status"] == "Completed"
        assert body["validation_results"]["isValid"] is True

        # Task 6 trace reflects its own 1-row scoped filter cleanly
        t6_out = body["task_results"][5]["outputData"]
        assert t6_out["filtered_row_count"] == 1
        assert t6_out["filter_scope"] == "task_only"

        # Final report MUST still cover ALL 7 source rows, all regions, all statuses, and all full-dataset IQR outliers!
        md = body["final_report"]["markdownContent"]
        assert "- **Rows processed:** 7\n" in md
        assert "Task-scoped filter" in md
        assert "### By `region`" in md
        assert "### By `status`" in md
        assert "| Completed | 5 |" in md
        assert "| Cancelled | 1 |" in md
        assert "order_id=ORD-7" in md
        assert "order_id=ORD-5" in md
        assert "order_id=ORD-6" in md
    finally:
        if csv_path.exists():
            csv_path.unlink()


def test_strict_approved_plan_no_implicit_report_and_no_implicit_prerequisites():
    """
    Verify strict approved-plan enforcement:
    1. When report_generation is ABSENT from the approved plan, final_report is None and synthesize_findings is not called.
    2. When report_generation runs WITHOUT csv_inspection/csv_analysis/calculator, it does NOT implicitly run them.
    """
    from app.schemas import TaskParameters

    class SpyGeminiClient(MockSuccessGeminiClient):
        def __init__(self):
            self.synthesize_calls = 0

        def synthesize_findings(self, objective, verified_metrics):
            self.synthesize_calls += 1
            return super().synthesize_findings(objective, verified_metrics)

    # 1. Plan WITHOUT report_generation -> final_report must be None, synthesize_findings never called
    spy1 = SpyGeminiClient()
    app1 = create_app(gemini_client=spy1)
    client1 = TestClient(app1)
    tasks_no_report = [
        TaskItem(
            id="task_1",
            name="Analyze Revenue by Region",
            description="Sum total_revenue by region.",
            tool="csv_analysis",
            dependencies=[],
            expected_output="Regional revenue",
            parameters=TaskParameters(metrics=["total_revenue"], group_by=["region"], operations=["sum"]),
        )
    ]
    res1 = client1.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_no_report",
            "user_id": "u1",
            "original_request": "Sum total_revenue by region",
            "approved_plan": {
                "version": 1,
                "hash": compute_plan_hash(tasks_no_report),
                "tasks": [t.model_dump() for t in tasks_no_report],
            },
            "file_path": str(SAMPLE_CSV),
        },
    )
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1["execution_status"] == "Completed"
    assert len(body1["task_results"]) == 1
    assert body1["final_report"] is None
    assert spy1.synthesize_calls == 0

    # 2. Plan with ONLY report_generation -> does NOT invoke inspection/analysis/calculator implicitly
    spy2 = SpyGeminiClient()
    app2 = create_app(gemini_client=spy2)
    client2 = TestClient(app2)
    tasks_report_only = [
        TaskItem(
            id="task_1",
            name="Generate Report Only",
            description="Compile report without prior analytical tasks.",
            tool="report_generation",
            dependencies=[],
            expected_output="Markdown report",
            parameters=TaskParameters(),
        )
    ]
    res2 = client2.post(
        "/ai/execute",
        json={
            "workflow_id": "wf_report_only",
            "user_id": "u1",
            "original_request": "Generate report only",
            "approved_plan": {
                "version": 1,
                "hash": compute_plan_hash(tasks_report_only),
                "tasks": [t.model_dump() for t in tasks_report_only],
            },
            "file_path": str(SAMPLE_CSV),
        },
    )
    assert res2.status_code == 200
    body2 = res2.json()
    assert body2["execution_status"] == "Completed"
    assert body2["final_report"] is not None
    assert spy2.synthesize_calls == 1
    md2 = body2["final_report"]["markdownContent"]
    assert "was not requested or executed in the approved plan" in md2
    assert "No statistical analysis (`csv_analysis`) or KPI calculation (`calculator`) was requested" in md2
    assert "No anomaly or IQR outlier check (`csv_analysis`) was requested" in md2
