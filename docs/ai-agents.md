# Multi-Agent Architecture Specification

AutoFlow AI implements exactly two specialized agents orchestrated through LangGraph.

---

## Agent 1: Planner Agent

### Objective
Transforms natural-language workflow objectives into structured, deterministic execution plans.

### Responsibilities
1. Parse the user's objective and dataset metadata (column names, types, sample row).
2. Decompose the request into sequential tasks.
3. Assign authorized tools to each task:
   - `csv_inspection`
   - `csv_analysis`
   - `calculator`
   - `report_generation`
4. Define explicit dependencies between tasks.
5. Return a validated Pydantic schema conforming to `WorkflowPlan`.

---

## Agent 2: Execution and Validation Agent

### Objective
Executes approved plans sequentially using authorized tools and validates all numerical outputs.

### Responsibilities
1. Load dataset safely into Pandas.
2. Execute each task step using deterministic tool functions.
3. Capture raw tool outputs and execution metrics.
4. Deterministically validate calculations (checking against division by zero, null distributions, and aggregation sanity).
5. Pass verified findings to Google Gemini for high-level qualitative synthesis and contextual recommendations.
6. Assemble a structured final report in Markdown.

---

## Authorized Tool Registry

| Tool | Purpose | Engine |
| :--- | :--- | :--- |
| `csv_inspector` | Reads columns, row counts, missing values, and dtypes | Pandas |
| `csv_analyzer` | Computes statistical summaries, aggregations, and trends | Pandas |
| `calculator` | Evaluates verified arithmetic, percentages, and ratios | Python math |
| `report_generator` | Compiles verified metrics into structured sections | Markdown formatter |
