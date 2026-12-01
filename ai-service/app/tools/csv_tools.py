import math
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
import numpy as np
import pandas as pd


_NON_METRIC_COL_PATTERNS = (
    "id",
    "index",
    "unnamed",
    "year",
    "month",
    "day",
    "zip",
    "postal",
    "code",
    "phone",
)

_METRIC_PRIORITY_KEYWORDS = (
    "revenue",
    "total",
    "amount",
    "salary",
    "income",
    "budget",
    "cost",
    "expense",
    "profit",
    "sales",
    "price",
    "score",
    "rating",
    "value",
    "balance",
    "duration",
    "delay",
    "hours",
    "quantity",
    "units",
    "count",
    "weight",
    "distance",
    "rate",
)


def _safe_float(val: Any, decimals: int = 2) -> Optional[float]:
    """Convert numpy/pandas numeric value to a JSON-safe rounded float."""
    if val is None or pd.isna(val):
        return None
    f = float(val)
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, decimals)


def _is_identifier_like(col_name: str) -> bool:
    tokens = [t for t in re.split(r"[^a-z0-9]+", col_name.lower()) if t]
    if not tokens:
        return False
    return any(tok in _NON_METRIC_COL_PATTERNS for tok in tokens)


def load_csv_dataframe(csv_path: Path, max_rows: int = 100_000) -> pd.DataFrame:
    """Safely read CSV into Pandas DataFrame with bounded row cap."""
    df = pd.read_csv(csv_path, nrows=max_rows)
    if df.shape[1] == 1:
        first_col = str(df.columns[0])
        if ";" in first_col:
            df = pd.read_csv(csv_path, sep=";", nrows=max_rows)
        elif "\t" in first_col:
            df = pd.read_csv(csv_path, sep="\t", nrows=max_rows)
    df.columns = [str(c).strip() for c in df.columns]
    return df


def _require_valid_dataframe(df: Optional[pd.DataFrame], tool_name: str) -> pd.DataFrame:
    """Ensure a non-empty DataFrame is loaded before executing Pandas data operations."""
    if df is None:
        raise ValueError(
            f"Tool '{tool_name}' requires an attached CSV dataset, but no dataset was provided."
        )
    if len(df.columns) == 0:
        raise ValueError(
            f"Tool '{tool_name}' cannot run: the CSV dataset contains no valid columns."
        )
    if df.empty:
        raise ValueError(
            f"Tool '{tool_name}' cannot run: the CSV dataset contains headers only (0 data rows)."
        )
    return df


def _pick_primary_metric_column(
    df: pd.DataFrame,
    objective: str = "",
    task_text: str = "",
) -> Optional[str]:
    """
    Select the most relevant numeric metric column across any domain:
    1. Prefer numeric columns explicitly named in the user's objective or task description.
    2. Exclude ID/year/code columns unless no other numeric columns exist.
    3. Match broad cross-domain metric keywords (revenue, salary, cost, score, duration, etc.).
    4. Fall back to the highest-variance non-ID numeric column.
    """
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    if not numeric_cols:
        return None

    non_id_cols = [c for c in numeric_cols if not _is_identifier_like(c)]
    candidates = non_id_cols or numeric_cols

    combined_text = f"{objective} {task_text}".lower()
    if combined_text.strip():
        for col in candidates:
            col_lower = col.lower()
            col_spaced = col_lower.replace("_", " ")
            if col_lower in combined_text or col_spaced in combined_text:
                return col

    for kw in _METRIC_PRIORITY_KEYWORDS:
        for col in candidates:
            if kw in col.lower():
                return col

    # Fallback: prefer a non-constant column with actual variance
    for col in candidates:
        if df[col].nunique(dropna=True) > 1:
            return col
    return candidates[0]


def json_safe_records(df_slice: pd.DataFrame) -> List[Dict[str, Any]]:
    records = df_slice.to_dict(orient="records")
    cleaned: List[Dict[str, Any]] = []
    for row in records:
        safe_row: Dict[str, Any] = {}
        for k, v in row.items():
            if pd.isna(v):
                safe_row[str(k)] = None
            elif isinstance(v, (np.integer,)):
                safe_row[str(k)] = int(v)
            elif isinstance(v, (np.floating, float)):
                safe_row[str(k)] = _safe_float(v, 4)
            else:
                safe_row[str(k)] = str(v)
        cleaned.append(safe_row)
    return cleaned


def run_csv_inspection(
    df: Optional[pd.DataFrame],
    task: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """Deterministic inspection of dataset schema, dtypes, nulls, and duplicates."""
    df = _require_valid_dataframe(df, "csv_inspection")

    missing_counts = {str(col): int(df[col].isna().sum()) for col in df.columns}
    dtypes = {str(col): str(df[col].dtype) for col in df.columns}
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    categorical_cols = [
        c for c in df.columns
        if c not in numeric_cols and not _is_identifier_like(c) and "date" not in c.lower()
    ]

    sample_rows = json_safe_records(df.head(3))

    result = {
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "columns": list(df.columns),
        "dtypes": dtypes,
        "missing_values": missing_counts,
        "total_missing_cells": int(sum(missing_counts.values())),
        "duplicate_rows": int(df.duplicated().sum()),
        "numeric_columns": numeric_cols,
        "categorical_columns": categorical_cols,
        "sample_rows": sample_rows,
    }
    context["inspection"] = result
    return result


def run_csv_analysis(
    df: Optional[pd.DataFrame],
    task: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """Deterministic Pandas statistical summaries, group-bys, categorical distributions, and anomaly checks."""
    df = _require_valid_dataframe(df, "csv_analysis")

    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    numeric_summary: Dict[str, Dict[str, Any]] = {}
    for col in numeric_cols:
        series = df[col].dropna()
        if series.empty:
            continue
        numeric_summary[col] = {
            "count": int(len(series)),
            "sum": _safe_float(series.sum()),
            "mean": _safe_float(series.mean()),
            "median": _safe_float(series.median()),
            "min": _safe_float(series.min()),
            "max": _safe_float(series.max()),
            "std": _safe_float(series.std()) if len(series) > 1 else 0.0,
        }

    task_text = f"{task.get('name', '')} {task.get('description', '')}"
    primary_metric = _pick_primary_metric_column(
        df,
        objective=context.get("objective", ""),
        task_text=task_text,
    )

    categorical_cols = [
        c for c in df.columns
        if c not in numeric_cols
        and not _is_identifier_like(c)
        and "date" not in c.lower()
        and 1 < df[c].nunique(dropna=True) <= 25
    ]
    if not categorical_cols:
        categorical_cols = [
            c for c in df.columns
            if c not in numeric_cols
            and not _is_identifier_like(c)
            and 1 <= df[c].nunique(dropna=True) <= 25
        ]

    grouped_breakdowns: Dict[str, List[Dict[str, Any]]] = {}
    categorical_distributions: Dict[str, List[Dict[str, Any]]] = {}

    if primary_metric:
        for cat_col in categorical_cols[:3]:
            grouped = (
                df.groupby(cat_col, dropna=False)[primary_metric]
                .agg(["count", "sum", "mean"])
                .reset_index()
                .sort_values(by="sum", ascending=False)
            )
            grouped_breakdowns[cat_col] = [
                {
                    "group": str(row[cat_col]) if not pd.isna(row[cat_col]) else "Missing",
                    "count": int(row["count"]),
                    "sum": _safe_float(row["sum"]),
                    "mean": _safe_float(row["mean"]),
                }
                for _, row in grouped.iterrows()
            ]
    else:
        # Purely categorical/text dataset: compute frequency breakdown per dimension
        total_rows = int(len(df))
        for cat_col in categorical_cols[:3]:
            vc = df[cat_col].fillna("Missing").astype(str).value_counts()
            categorical_distributions[cat_col] = [
                {
                    "group": str(val),
                    "count": int(cnt),
                    "share_percent": round((int(cnt) / total_rows) * 100.0, 2) if total_rows > 0 else 0.0,
                }
                for val, cnt in vc.items()
            ]

    # Deterministic anomaly checks across any numeric domain
    anomalies: List[Dict[str, Any]] = []
    for col in numeric_cols:
        series = df[col].dropna()
        if series.empty:
            continue
        neg_count = int((series < 0).sum())
        if neg_count > 0:
            anomalies.append({
                "type": "negative_values",
                "column": col,
                "count": neg_count,
            })

        if not _is_identifier_like(col) and len(series) >= 4:
            q1 = float(series.quantile(0.25))
            q3 = float(series.quantile(0.75))
            iqr = q3 - q1
            if iqr > 0:
                lower = q1 - 1.5 * iqr
                upper = q3 + 1.5 * iqr
                outliers = series[(series < lower) | (series > upper)]
                if len(outliers) > 0:
                    anomalies.append({
                        "type": "iqr_outliers",
                        "column": col,
                        "count": int(len(outliers)),
                        "lower_bound": round(lower, 2),
                        "upper_bound": round(upper, 2),
                    })

    # Optional sales line-item consistency check when those 3 specific columns exist
    if {"units_sold", "unit_price", "total_revenue"}.issubset(set(df.columns)):
        expected = df["units_sold"] * df["unit_price"]
        diff = (expected - df["total_revenue"]).abs()
        mismatches = df[diff > 0.01]
        if not mismatches.empty:
            anomalies.append({
                "type": "revenue_formula_mismatch",
                "count": int(len(mismatches)),
                "max_delta": _safe_float(diff.max(), 4),
            })

    result = {
        "primary_metric": primary_metric,
        "numeric_summary": numeric_summary,
        "grouped_breakdowns": grouped_breakdowns,
        "categorical_distributions": categorical_distributions,
        "anomalies": anomalies,
    }
    context["analysis"] = result
    return result


def run_calculator(
    df: Optional[pd.DataFrame],
    task: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """Deterministic Python/Pandas KPI calculations with zero-division protection."""
    df = _require_valid_dataframe(df, "calculator")

    analysis = context.get("analysis") or run_csv_analysis(df, task, context)
    task_text = f"{task.get('name', '')} {task.get('description', '')}"
    primary_metric = analysis.get("primary_metric") or _pick_primary_metric_column(
        df,
        objective=context.get("objective", ""),
        task_text=task_text,
    )
    row_count = int(len(df))

    kpis: Dict[str, Any] = {
        "total_records": row_count,
    }

    if primary_metric and primary_metric in df.columns:
        total_val = float(df[primary_metric].fillna(0).sum())
        kpis[f"total_{primary_metric}"] = round(total_val, 2)
        kpis[f"average_{primary_metric}_per_record"] = (
            round(total_val / row_count, 2) if row_count > 0 else 0.0
        )

        shares: Dict[str, List[Dict[str, Any]]] = {}
        for dim, rows in analysis.get("grouped_breakdowns", {}).items():
            dim_shares: List[Dict[str, Any]] = []
            for entry in rows:
                entry_sum = float(entry.get("sum") or 0.0)
                pct = round((entry_sum / total_val) * 100.0, 2) if total_val != 0 else 0.0
                dim_shares.append({
                    "group": entry["group"],
                    "count": entry["count"],
                    "value": round(entry_sum, 2),
                    "mean": entry.get("mean"),
                    "share_percent": pct,
                })
            shares[dim] = dim_shares
        kpis["category_shares"] = shares
    elif analysis.get("categorical_distributions"):
        kpis["categorical_shares"] = analysis["categorical_distributions"]
        kpis["notice"] = "No numeric columns found; computed deterministic categorical shares."

    if "units_sold" in df.columns:
        total_units = int(df["units_sold"].fillna(0).sum())
        kpis["total_units_sold"] = total_units
        if primary_metric and total_units > 0:
            total_val = float(df[primary_metric].fillna(0).sum())
            kpis["weighted_avg_unit_value"] = round(total_val / total_units, 2)

    result = {"kpis": kpis}
    context["calculations"] = result
    return result


def run_report_generation(
    df: Optional[pd.DataFrame],
    task: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """Compile verified multi-domain metrics and optional qualitative synthesis into Markdown."""
    df = _require_valid_dataframe(df, "report_generation")

    if not context.get("inspection"):
        run_csv_inspection(df, task, context)
    if not context.get("analysis"):
        run_csv_analysis(df, task, context)
    if not context.get("calculations"):
        run_calculator(df, task, context)

    inspection = context.get("inspection") or {}
    analysis = context.get("analysis") or {}
    calculations = context.get("calculations") or {}
    kpis = calculations.get("kpis", {})
    primary_metric = analysis.get("primary_metric")
    numeric_summary = analysis.get("numeric_summary", {})

    objective = context.get("objective", "Dataset Analysis")
    workflow_name = context.get("workflow_name", "AutoFlow Workflow")

    row_count = inspection.get("row_count", len(df))
    col_count = inspection.get("column_count", len(df.columns))

    lines: List[str] = [
        f"# {workflow_name} — Verified Execution Report",
        "",
        f"**Objective:** {objective}",
        "",
        "## 1. Dataset Overview",
        f"- **Rows processed:** {row_count}",
        f"- **Columns:** {col_count} ({', '.join(inspection.get('columns', []))})",
        f"- **Missing cells:** {inspection.get('total_missing_cells', 0)}",
        f"- **Duplicate rows:** {inspection.get('duplicate_rows', 0)}",
        "",
        "## 2. Verified Key Metrics (Deterministic Pandas)",
    ]

    if primary_metric and f"total_{primary_metric}" in kpis:
        lines.append(f"- **Primary Metric Selected:** `{primary_metric}`")
        lines.append(
            f"- **Total `{primary_metric}`:** {kpis[f'total_{primary_metric}']:,.2f}"
        )
        lines.append(
            f"- **Average `{primary_metric}` per record:** {kpis.get(f'average_{primary_metric}_per_record', 0):,.2f}"
        )
    elif kpis.get("notice"):
        lines.append(f"- **Records:** {row_count} ({kpis['notice']})")

    if "total_units_sold" in kpis:
        lines.append(f"- **Total `units_sold`:** {kpis['total_units_sold']:,}")
    if "weighted_avg_unit_value" in kpis:
        lines.append(f"- **Weighted average unit value:** {kpis['weighted_avg_unit_value']:,.2f}")

    # Complete summary table across ALL numeric columns so any domain metric is covered
    if numeric_summary:
        lines.append("")
        lines.append("### Numeric Columns Statistical Summary")
        lines.append("| Column | Count | Sum | Mean | Median | Min | Max |")
        lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for col, stats in numeric_summary.items():
            lines.append(
                f"| `{col}` | {stats['count']} | {stats['sum']:,.2f} | {stats['mean']:,.2f} | "
                f"{stats['median']:,.2f} | {stats['min']:,.2f} | {stats['max']:,.2f} |"
            )

    tables: List[Dict[str, Any]] = []
    category_shares = kpis.get("category_shares", {})
    categorical_shares = kpis.get("categorical_shares", {})

    if category_shares:
        lines.append("")
        lines.append(f"## 3. Breakdown by Dimension (`{primary_metric}`)")
        for dim, items in category_shares.items():
            lines.append(f"### By `{dim}`")
            lines.append("| Group | Count | Total | Mean | Share (%) |")
            lines.append("| :--- | ---: | ---: | ---: | ---: |")
            for item in items:
                mean_str = f"{item['mean']:,.2f}" if item.get("mean") is not None else "—"
                lines.append(
                    f"| {item['group']} | {item.get('count', '—')} | {item['value']:,.2f} | "
                    f"{mean_str} | {item['share_percent']:.2f}% |"
                )
            lines.append("")
            tables.append({"dimension": dim, "rows": items})
    elif categorical_shares:
        lines.append("")
        lines.append("## 3. Categorical Frequency Distributions")
        for dim, items in categorical_shares.items():
            lines.append(f"### By `{dim}`")
            lines.append("| Group | Count | Share (%) |")
            lines.append("| :--- | ---: | ---: |")
            for item in items:
                lines.append(f"| {item['group']} | {item['count']} | {item['share_percent']:.2f}% |")
            lines.append("")
            tables.append({"dimension": dim, "rows": items})

    anomalies = analysis.get("anomalies", [])
    lines.append("## 4. Data Validation & Anomalies")
    if anomalies:
        for anom in anomalies:
            atype = anom.get("type")
            if atype == "negative_values":
                lines.append(
                    f"- **Negative values** in `{anom['column']}`: {anom['count']} record(s) below 0."
                )
            elif atype == "iqr_outliers":
                lines.append(
                    f"- **Statistical outliers (IQR)** in `{anom['column']}`: {anom['count']} record(s) "
                    f"outside [{anom['lower_bound']:,.2f}, {anom['upper_bound']:,.2f}]."
                )
            elif atype == "revenue_formula_mismatch":
                lines.append(
                    f"- **Line-item arithmetic mismatch**: {anom['count']} row(s) with max delta {anom['max_delta']}."
                )
            else:
                lines.append(f"- **{atype}**: {anom}")
    else:
        lines.append("- No negative values, statistical outliers, or formula discrepancies detected.")

    qualitative = context.get("qualitative_synthesis") or {}
    recommendations = qualitative.get("recommendations") or [
        "Focus attention on the highest-contributing segments highlighted in the breakdown tables.",
        "Review any flagged missing values, negative entries, or statistical outliers before operational decisions.",
    ]
    summary_text = qualitative.get("summary") or (
        f"Processed {row_count} records deterministically across {col_count} columns."
    )

    lines.append("")
    lines.append("## 5. Executive Summary & Recommendations")
    lines.append(summary_text)
    lines.append("")
    for rec in recommendations:
        lines.append(f"- {rec}")

    markdown_content = "\n".join(lines)
    report = {
        "summary": summary_text,
        "markdownContent": markdown_content,
        "tables": tables,
        "recommendations": recommendations,
    }
    context["final_report"] = report
    return report


ToolHandler = Callable[[Optional[pd.DataFrame], Dict[str, Any], Dict[str, Any]], Dict[str, Any]]

TOOL_REGISTRY: Dict[str, ToolHandler] = {
    "csv_inspection": run_csv_inspection,
    "csv_analysis": run_csv_analysis,
    "calculator": run_calculator,
    "report_generation": run_report_generation,
}
