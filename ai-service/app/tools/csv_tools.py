import math
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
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

_HIGH_PRIORITY_METRIC_KEYWORDS = (
    "revenue",
    "total",
    "amount",
    "salary",
    "income",
    "budget",
    "cost",
    "expense",
    "profit",
    "price",
    "score",
    "rating",
    "value",
    "balance",
    "margin",
    "sales",
)

_MEDIUM_PRIORITY_METRIC_KEYWORDS = (
    "duration",
    "delay",
    "hours",
    "weight",
    "distance",
    "rate",
)

_VOLUME_METRIC_KEYWORDS = (
    "units",
    "quantity",
    "qty",
    "count",
    "tenure",
)

_SUPPORTED_OPERATIONS = {
    "inspect",
    "missing_values",
    "duplicates",
    "sum",
    "mean",
    "average",
    "avg",
    "median",
    "min",
    "max",
    "std",
    "count",
    "ratio",
    "weighted_avg",
    "share_percent",
    "outliers",
    "anomalies",
}


def _safe_float(val: Any, decimals: int = 2) -> Optional[float]:
    """Convert numpy/pandas numeric value to a JSON-safe rounded float."""
    if val is None or pd.isna(val):
        return None
    f = float(val)
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, decimals)


_BUSINESS_ID_TOKENS = (
    "id",
    "uuid",
    "key",
    "ref",
    "sku",
    "ticket",
    "shipment",
    "employee",
    "order",
    "customer",
    "invoice",
    "record",
    "account",
    "transaction",
)

_DATE_OR_CONTACT_TOKENS = ("year", "month", "day", "date", "zip", "postal", "phone")


def _is_identifier_like(col_name: str) -> bool:
    tokens = [t for t in re.split(r"[^a-z0-9]+", col_name.lower()) if t]
    if not tokens:
        return False
    return any(tok in _NON_METRIC_COL_PATTERNS for tok in tokens)


def _is_business_identifier_column(col_name: str) -> bool:
    """Detect genuine business entity identifier columns while excluding date parts and contact fields."""
    tokens = [t for t in re.split(r"[^a-z0-9]+", col_name.lower()) if t]
    if not tokens:
        return False
    if any(tok in _DATE_OR_CONTACT_TOKENS for tok in tokens):
        return False
    if any(tok in _BUSINESS_ID_TOKENS for tok in tokens):
        return True
    return "code" in tokens


def _pick_row_identifier_column(df: pd.DataFrame) -> Optional[str]:
    """Detect the best business identifier column across any domain (string or numeric IDs)."""
    row_count = len(df)
    if row_count == 0:
        return None
    # Prefer non-numeric business identifiers (e.g. ORD-1006, EMP-101, SHP-999)
    for col in df.columns:
        if not pd.api.types.is_numeric_dtype(df[col]) and _is_business_identifier_column(str(col)):
            if df[col].nunique(dropna=True) >= row_count * 0.5:
                return str(col)
    # Fallback to numeric business identifiers (e.g. employee_id = 101, 102)
    for col in df.columns:
        if _is_business_identifier_column(str(col)) and df[col].nunique(dropna=True) >= row_count * 0.5:
            return str(col)
    return None


def _coerce_numeric_like_series(series: pd.Series) -> Tuple[Optional[pd.Series], pd.Series]:
    """
    If an object-dtype column is predominantly numeric (>=70% parseable non-null values),
    return (coerced_numeric_series, invalid_entry_mask) without mutating the source DataFrame.
    Returns (None, empty_mask) for genuine text/categorical columns.
    """
    if pd.api.types.is_numeric_dtype(series):
        return series, pd.Series(False, index=series.index)
    non_null = series.dropna()
    if non_null.empty:
        return None, pd.Series(False, index=series.index)
    cleaned_text = non_null.astype(str).str.strip().str.replace(",", "", regex=False)
    parsed = pd.to_numeric(cleaned_text, errors="coerce")
    valid_ratio = float(parsed.notna().sum()) / float(len(non_null))
    if valid_ratio < 0.70:
        return None, pd.Series(False, index=series.index)

    full_coerced = pd.Series(np.nan, index=series.index, dtype="float64")
    full_coerced.loc[non_null.index] = parsed
    invalid_mask = pd.Series(False, index=series.index)
    invalid_mask.loc[non_null.index] = parsed.isna()
    return full_coerced, invalid_mask


def _metric_priority_score(col_name: str, df: pd.DataFrame) -> Tuple[int, int]:
    """Rank outcome/value metrics above volume/count metrics and identifier columns."""
    lower = col_name.lower()
    is_float = 1 if pd.api.types.is_float_dtype(df[col_name]) else 0

    if _is_identifier_like(col_name):
        return (0, is_float)
    if any(kw in lower for kw in _HIGH_PRIORITY_METRIC_KEYWORDS):
        # Penalize if it's purely a count/units column that happens to contain nothing high-tier
        return (4, is_float)
    if any(kw in lower for kw in _MEDIUM_PRIORITY_METRIC_KEYWORDS):
        return (3, is_float)
    if any(kw in lower for kw in _VOLUME_METRIC_KEYWORDS):
        return (2, is_float)
    return (2, is_float)


def _resolve_column_name(df: pd.DataFrame, col_name: str) -> str:
    """Resolve an explicitly requested column name strictly against df.columns."""
    cleaned = str(col_name).strip()
    if cleaned in df.columns:
        return cleaned
    lower_map = {str(c).lower(): str(c) for c in df.columns}
    if cleaned.lower() in lower_map:
        return lower_map[cleaned.lower()]
    raise ValueError(
        f"Incompatible plan parameter: column '{col_name}' does not exist in dataset. "
        f"Available columns: {', '.join(df.columns)}"
    )


def _require_numeric_column(df: pd.DataFrame, col_name: str) -> str:
    resolved = _resolve_column_name(df, col_name)
    if pd.api.types.is_numeric_dtype(df[resolved]):
        return resolved
    if not _is_business_identifier_column(resolved):
        coerced, _ = _coerce_numeric_like_series(df[resolved])
        if coerced is not None:
            return resolved
    raise ValueError(
        f"Incompatible operation: column '{resolved}' has non-numeric type "
        f"({df[resolved].dtype}) and cannot be used for numerical calculation."
    )


def _prepare_working_dataframe(
    df: pd.DataFrame,
    candidate_numeric_cols: Optional[List[str]] = None,
) -> Tuple[pd.DataFrame, List[Dict[str, Any]]]:
    """
    Create a non-mutating copy of df where corrupted numeric-like object columns are
    safely parsed to float64 while recording every unparseable row in invalid_numeric_anomalies.
    """
    work_df = df.copy()
    id_col = _pick_row_identifier_column(work_df)
    invalid_anomalies: List[Dict[str, Any]] = []
    cols_to_check = candidate_numeric_cols or [
        str(c) for c in work_df.columns
        if not _is_business_identifier_column(str(c)) and not _is_identifier_like(str(c))
    ]
    for col in cols_to_check:
        if col not in work_df.columns or pd.api.types.is_numeric_dtype(work_df[col]):
            continue
        if _is_business_identifier_column(col):
            continue
        coerced, invalid_mask = _coerce_numeric_like_series(work_df[col])
        if coerced is not None:
            work_df[col] = coerced
            bad_count = int(invalid_mask.sum())
            if bad_count > 0:
                bad_rows = df.loc[invalid_mask]
                invalid_anomalies.append({
                    "type": "invalid_numeric_values",
                    "column": col,
                    "count": bad_count,
                    "identifier_column": id_col or "row_number",
                    "affected_rows": [
                        {
                            "row_identifier": str(r[id_col]) if id_col else f"row_{int(idx) + 1}",
                            "identifier_column": id_col or "row_number",
                            "row_index": int(idx) + 1,
                            "value": str(r[col]),
                        }
                        for idx, r in bad_rows.head(15).iterrows()
                    ],
                    "truncated": bad_count > 15,
                })
    return work_df, invalid_anomalies


def _extract_mentioned_columns(df: pd.DataFrame, text: str) -> List[str]:
    """Find all DataFrame columns explicitly mentioned in natural-language text, in text order."""
    if not text:
        return []
    text_lower = text.lower()
    hits: List[Tuple[int, str]] = []
    for col in df.columns:
        col_str = str(col)
        col_lower = col_str.lower()
        patterns = [re.escape(col_lower)]
        if "_" in col_lower:
            patterns.append(re.escape(col_lower.replace("_", " ")))
        earliest = None
        for pat in patterns:
            m = re.search(rf"(?<![a-z0-9_]){pat}(?![a-z0-9_])", text_lower)
            if m and (earliest is None or m.start() < earliest):
                earliest = m.start()
        if earliest is not None:
            hits.append((earliest, col_str))
    hits.sort(key=lambda item: item[0])
    seen = set()
    ordered: List[str] = []
    for _, col_name in hits:
        if col_name not in seen:
            seen.add(col_name)
            ordered.append(col_name)
    return ordered


def _infer_derived_from_text(
    df: pd.DataFrame,
    task_text: str,
    numeric_candidates: List[str],
) -> List[Dict[str, Any]]:
    """
    Deterministically infer explicit ratio/weighted-average instructions when task.parameters
    was not explicitly structured (e.g., 'revenue per unit', 'revenu moyen par unité').
    """
    if not task_text or len(numeric_candidates) < 2:
        return []

    lower = task_text.lower()
    # Check for explicit "A / B" formula in text
    slash_match = re.search(r"([a-zA-Z0-9_]+)\s*/\s*([a-zA-Z0-9_]+)", task_text)
    if slash_match:
        left, right = slash_match.group(1), slash_match.group(2)
        col_map = {str(c).lower(): str(c) for c in df.columns}
        if left.lower() in col_map and right.lower() in col_map:
            num = _require_numeric_column(df, col_map[left.lower()])
            den = _require_numeric_column(df, col_map[right.lower()])
            return [{
                "name": f"{num}_per_{den}",
                "operation": "ratio",
                "numerator": num,
                "denominator": den,
                "column": None,
            }]

    # Check for "per unit" / "par unité" / "per item" / "weighted average"
    asks_per_unit = any(
        phrase in lower
        for phrase in ("per unit", "par unité", "par unite", "per item", "weighted average", "moyenne pondérée")
    )
    if asks_per_unit:
        unit_cols = [
            c for c in numeric_candidates
            if any(k in c.lower() for k in ("unit", "qty", "quantity"))
        ]
        value_cols = [
            c for c in numeric_candidates
            if c not in unit_cols and not _is_identifier_like(c)
        ]
        if unit_cols and value_cols:
            # Prefer highest-priority value column (e.g. total_revenue over unit_price)
            value_cols.sort(key=lambda c: _metric_priority_score(c, df), reverse=True)
            num = value_cols[0]
            den = unit_cols[0]
            return [{
                "name": f"avg_{num}_per_{den}",
                "operation": "weighted_avg",
                "numerator": num,
                "denominator": den,
                "column": None,
            }]

    return []


def _infer_sorting_from_text(
    df: pd.DataFrame,
    task_text: str,
    candidate_metrics: List[str],
    derived_names: List[str],
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Infer explicit ranking metric, stat (sum/mean/count), and order (asc/desc) when parameters omit them."""
    if not task_text:
        return None, None, None
    lower = task_text.lower()
    has_ranking_cue = any(
        kw in lower
        for kw in ("rank", "sort", "order by", "highest", "lowest", "top ", "bottom ", "classement", "trier", "croissant", "décroissant", "decroissant")
    )
    if not has_ranking_cue:
        return None, None, None

    sort_order: Optional[str] = None
    if any(kw in lower for kw in ("lowest", "smallest", "ascending", "bottom ", "least", "min ", "croissant", "plus bas", "plus faible")):
        sort_order = "asc"
    elif any(kw in lower for kw in ("highest", "largest", "descending", "top ", "most", "décroissant", "decroissant", "plus élevé", "rank")):
        sort_order = "desc"

    sort_stat: Optional[str] = None
    if any(kw in lower for kw in ("average", "mean", "avg", "moyen", "moyenne")):
        sort_stat = "mean"
    elif "median" in lower or "médiane" in lower:
        sort_stat = "median"
    elif any(kw in lower for kw in ("count", "effectif", "number of", "nombre de")):
        sort_stat = "count"
    elif any(kw in lower for kw in ("total", "sum", "somme")):
        sort_stat = "sum"

    sort_by: Optional[str] = None
    # Prefer a derived metric name explicitly mentioned
    for d_name in derived_names:
        if d_name.lower() in lower:
            sort_by = d_name
            break
    if sort_by is None:
        # Look for "by [average/total] <metric>" or "rank ... <metric>"
        mentioned = _extract_mentioned_columns(df, task_text)
        for c in mentioned:
            if c in candidate_metrics:
                sort_by = c
                # Keep checking if a later cue explicitly says "rank ... by average <metric>"
                if re.search(rf"\b(rank|sort|order)\b.*\b{re.escape(c.lower())}\b", lower):
                    sort_by = c
                    break
    return sort_by, sort_stat, sort_order


def _apply_task_filters(
    df: pd.DataFrame,
    filters: List[Dict[str, Any]],
) -> pd.DataFrame:
    """Apply validated read-only filter predicates onto a fresh copy of df without mutating source data."""
    if not filters:
        return df
    mask = pd.Series(True, index=df.index)
    for f in filters:
        col = f["column"]
        op = f["operator"]
        val = f.get("value")
        series = df[col]

        if op in ("gt", "gte", "lt", "lte"):
            num_series = pd.to_numeric(series, errors="coerce")
            num_val = float(val)
            if op == "gt":
                mask &= num_series > num_val
            elif op == "gte":
                mask &= num_series >= num_val
            elif op == "lt":
                mask &= num_series < num_val
            else:
                mask &= num_series <= num_val
        elif op == "in":
            vals = val if isinstance(val, list) else [val]
            norm_vals = {str(v).strip().lower() for v in vals}
            mask &= series.astype(str).str.strip().str.lower().isin(norm_vals)
        elif op == "contains":
            mask &= series.fillna("").astype(str).str.lower().str.contains(str(val).lower(), regex=False)
        elif op in ("eq", "ne"):
            if pd.api.types.is_numeric_dtype(series) and isinstance(val, (int, float)):
                cond = series == val
            else:
                cond = series.fillna("").astype(str).str.strip().str.lower() == str(val).strip().lower()
            mask &= cond if op == "eq" else ~cond
    return df.loc[mask].copy()


def _resolve_task_directives(
    df: pd.DataFrame,
    task: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Resolve explicit plan parameters (columns, metrics, group_by, operations, derived_metrics,
    group_combinations, sorting, limit, filters) and validate strictly against the DataFrame schema.
    """
    raw_params = task.get("parameters") or {}
    task_text = f"{task.get('name', '')} {task.get('description', '')} {task.get('expected_output', '')}".strip()

    explicit_columns = raw_params.get("columns") or []
    explicit_metrics = raw_params.get("metrics") or []
    explicit_group_by = raw_params.get("group_by") or []
    explicit_operations = [str(op).lower().strip() for op in (raw_params.get("operations") or [])]
    explicit_derived = raw_params.get("derived_metrics") or []
    explicit_group_combos = raw_params.get("group_combinations") or []
    explicit_sort_by = raw_params.get("sort_by")
    explicit_sort_stat = raw_params.get("sort_stat")
    explicit_sort_order = raw_params.get("sort_order")
    explicit_limit = raw_params.get("limit")
    explicit_filters = raw_params.get("filters") or []

    # 1. Validate explicit operations
    for op in explicit_operations:
        if op not in _SUPPORTED_OPERATIONS:
            raise ValueError(
                f"Unsupported operation '{op}' requested by plan task '{task.get('name', '')}'."
            )

    # 2. Validate explicit columns & metrics & group_by & group_combinations strictly
    resolved_columns = [_resolve_column_name(df, c) for c in explicit_columns]
    resolved_metrics: List[str] = []
    for m in explicit_metrics:
        resolved_col = _resolve_column_name(df, m)
        if (
            not pd.api.types.is_numeric_dtype(df[resolved_col])
            and "count" in explicit_operations
            and _is_business_identifier_column(resolved_col)
        ):
            if resolved_col not in resolved_columns:
                resolved_columns.append(resolved_col)
            continue
        resolved_metrics.append(_require_numeric_column(df, resolved_col))
    resolved_group_by = [_resolve_column_name(df, g) for g in explicit_group_by]

    resolved_group_combinations: List[List[str]] = []
    for combo in explicit_group_combos:
        resolved_combo = [_resolve_column_name(df, g) for g in combo]
        if len(resolved_combo) >= 2:
            resolved_group_combinations.append(resolved_combo)

    # Validate explicit filters strictly
    resolved_filters: List[Dict[str, Any]] = []
    for f in explicit_filters:
        f_dict = dict(f) if not isinstance(f, dict) else f
        f_col = _resolve_column_name(df, f_dict.get("column", ""))
        f_op = str(f_dict.get("operator", "eq")).lower().strip()
        if f_op not in {"eq", "ne", "gt", "gte", "lt", "lte", "in", "contains"}:
            raise ValueError(f"Unsupported filter operator '{f_op}' in task '{task.get('name', '')}'.")
        f_val = f_dict.get("value")
        if f_op in ("gt", "gte", "lt", "lte"):
            try:
                float(f_val)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Filter operator '{f_op}' on column '{f_col}' requires a numeric value."
                ) from exc
            _require_numeric_column(df, f_col)
        resolved_filters.append({"column": f_col, "operator": f_op, "value": f_val})

    # Validate explicit derived formulas
    resolved_derived: List[Dict[str, Any]] = []
    for d in explicit_derived:
        d_dict = dict(d) if not isinstance(d, dict) else d
        op = str(d_dict.get("operation", "")).lower().strip()
        if op not in {"ratio", "weighted_avg", "sum", "mean", "median", "min", "max", "count", "share_percent"}:
            raise ValueError(f"Unsupported derived operation '{op}' in task '{task.get('name', '')}'.")

        num = d_dict.get("numerator")
        den = d_dict.get("denominator")
        col = d_dict.get("column")

        if op in ("ratio", "weighted_avg"):
            if not num or not den:
                raise ValueError(
                    f"Derived metric '{d_dict.get('name', op)}' requires both 'numerator' and 'denominator'."
                )
            num = _require_numeric_column(df, num)
            den = _require_numeric_column(df, den)
        elif op != "count" and col:
            col = _require_numeric_column(df, col)
        elif col:
            col = _resolve_column_name(df, col)

        resolved_derived.append({
            "name": str(d_dict.get("name") or f"{op}_{num or col}"),
            "operation": op,
            "numerator": num,
            "denominator": den,
            "column": col,
            "description": d_dict.get("description") or "",
        })

    # 3. Extract mentioned columns from natural-language task description ONLY when explicit parameters
    #    are absent; never override a structured plan via NLP fallback on context["objective"].
    has_explicit_params = task.get("parameters") is not None
    allow_text_inference = not has_explicit_params and not context.get("has_explicit_plan_parameters")
    mentioned = _extract_mentioned_columns(df, task_text) if not has_explicit_params else []
    if allow_text_inference and not mentioned and not resolved_metrics and not resolved_group_by:
        mentioned = _extract_mentioned_columns(df, context.get("objective", ""))

    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()

    if not has_explicit_params and not resolved_metrics:
        for c in mentioned:
            if c in numeric_cols and not _is_identifier_like(c) and c not in resolved_metrics:
                resolved_metrics.append(c)

    if not has_explicit_params and not resolved_group_by:
        for c in mentioned:
            if c not in numeric_cols and not _is_identifier_like(c) and "date" not in c.lower():
                if c not in resolved_group_by:
                    resolved_group_by.append(c)
        # Support explicit "by <dim_col>" if specifically named (excluding identifiers)
        for c in mentioned:
            if (
                c not in resolved_group_by
                and c not in resolved_metrics
                and not _is_identifier_like(c)
            ):
                c_l = c.lower()
                if re.search(rf"\b(by|par|per)\s+{re.escape(c_l)}\b", task_text.lower()):
                    resolved_group_by.append(c)

    # 4. Also check derived formulas mentioned in text only when explicit derived_metrics is absent
    #    and either parameters are unstructured or ratio/weighted_avg was requested in operations.
    if (
        not resolved_derived
        and task.get("tool") in ("calculator", "csv_analysis")
        and (
            not has_explicit_params
            or any(op in ("ratio", "weighted_avg") for op in explicit_operations)
        )
    ):
        plan_metrics_ctx = list(context.get("plan_metrics") or [])
        all_non_id = [c for c in numeric_cols if not _is_identifier_like(c)]
        candidate_pool = (
            _merge_unique(resolved_metrics, plan_metrics_ctx)
            if has_explicit_params
            else _merge_unique(resolved_metrics, _merge_unique(plan_metrics_ctx, all_non_id))
        )
        resolved_derived = _infer_derived_from_text(df, task_text, candidate_pool)

    # Fallback ONLY when explicit_metrics was not provided at all
    if not explicit_metrics and not resolved_metrics:
        for c in resolved_columns:
            if c in numeric_cols and not _is_identifier_like(c) and c not in resolved_metrics:
                resolved_metrics.append(c)

    # 5. Validate / infer sorting & ranking directives
    derived_names = [d["name"] for d in resolved_derived] + list((context.get("derived_results") or {}).keys())
    resolved_sort_by: Optional[str] = None
    if explicit_sort_by:
        if str(explicit_sort_by).lower() in ("count", "records"):
            resolved_sort_by = "count"
        elif explicit_sort_by in derived_names:
            resolved_sort_by = explicit_sort_by
        else:
            resolved_sort_by = _resolve_column_name(df, explicit_sort_by)

    resolved_sort_stat = str(explicit_sort_stat).lower().strip() if explicit_sort_stat else None
    resolved_sort_order = str(explicit_sort_order).lower().strip() if explicit_sort_order else None

    if resolved_sort_by is None and resolved_sort_stat is None and resolved_sort_order is None:
        inf_by, inf_stat, inf_order = _infer_sorting_from_text(
            df,
            task_text,
            resolved_metrics or list(context.get("plan_metrics") or []),
            derived_names,
        )
        resolved_sort_by, resolved_sort_stat, resolved_sort_order = inf_by, inf_stat, inf_order

    return {
        "columns": resolved_columns,
        "metrics": resolved_metrics,
        "group_by": resolved_group_by,
        "group_combinations": resolved_group_combinations,
        "operations": explicit_operations,
        "derived_metrics": resolved_derived,
        "filters": resolved_filters,
        "sort_by": resolved_sort_by,
        "sort_stat": resolved_sort_stat,
        "sort_order": resolved_sort_order,
        "limit": int(explicit_limit) if explicit_limit is not None else None,
        "has_explicit_metrics": bool(explicit_metrics or any(c in numeric_cols for c in mentioned)),
    }


def _pick_primary_metric_column(
    df: pd.DataFrame,
    preferred_metrics: Optional[List[str]] = None,
) -> Optional[str]:
    """Select the highest-priority numeric metric column among requested metrics or dataset candidates."""
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    if not numeric_cols:
        return None

    pool = [c for c in (preferred_metrics or []) if c in numeric_cols]
    if not pool:
        non_id_cols = [c for c in numeric_cols if not _is_identifier_like(c)]
        pool = non_id_cols or numeric_cols

    ranked = sorted(
        pool,
        key=lambda c: (_metric_priority_score(c, df), df[c].nunique(dropna=True)),
        reverse=True,
    )
    return ranked[0] if ranked else None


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
    work_df, invalid_numeric_anomalies = _prepare_working_dataframe(df)
    directives = _resolve_task_directives(work_df, task, context)
    scoped_filter_only = _is_task_scoped_filter(task, directives, context)
    if directives["filters"] and not scoped_filter_only:
        context["active_filters"] = directives["filters"]
    active_filters = (
        directives["filters"]
        if scoped_filter_only
        else (directives["filters"] or context.get("active_filters") or [])
    )
    work_df = _apply_task_filters(work_df, active_filters)

    target_cols = directives["columns"] or list(work_df.columns)
    missing_counts = {str(col): int(work_df[col].isna().sum()) for col in target_cols}
    missing_by_col = {col: cnt for col, cnt in missing_counts.items() if cnt > 0}
    dtypes = {str(col): str(df[col].dtype) for col in target_cols}
    numeric_cols = work_df.select_dtypes(include=[np.number]).columns.tolist()
    categorical_cols = [
        c for c in work_df.columns
        if c not in numeric_cols and not _is_identifier_like(c) and "date" not in c.lower()
    ]

    # Exact duplicate rows vs duplicate business identifiers (supporting string and numeric IDs)
    dup_row_mask = work_df.duplicated(keep="first")
    duplicate_row_indices = [int(idx) + 1 for idx in work_df.index[dup_row_mask][:15]]

    identifier_columns = [
        str(c) for c in work_df.columns
        if _is_business_identifier_column(str(c))
    ]
    duplicate_identifiers: Dict[str, Dict[str, Any]] = {}
    for col in identifier_columns:
        non_null_mask = work_df[col].notna()
        duplicated_all = non_null_mask & work_df[col].duplicated(keep=False)
        duplicated_extra = non_null_mask & work_df[col].duplicated(keep="first")
        duplicate_values = (
            work_df.loc[duplicated_all, col].astype(str).drop_duplicates().tolist()
        )
        duplicate_identifiers[col] = {
            "duplicate_count": int(duplicated_extra.sum()),
            "affected_row_count": int(duplicated_all.sum()),
            "duplicate_values": duplicate_values[:20],
            "truncated": len(duplicate_values) > 20,
        }

    result = {
        "row_count": int(len(work_df)),
        "source_row_count": int(len(df)),
        "column_count": int(len(work_df.columns)),
        "inspected_columns": target_cols,
        "columns": list(work_df.columns),
        "dtypes": dtypes,
        "missing_values": missing_counts,
        "missing_values_by_column": missing_by_col,
        "total_missing_cells": int(sum(int(work_df[c].isna().sum()) for c in work_df.columns)),
        "duplicate_rows": int(dup_row_mask.sum()),
        "duplicate_row_indices": duplicate_row_indices,
        "identifier_columns": identifier_columns,
        "duplicate_identifiers": duplicate_identifiers,
        "invalid_numeric_anomalies": invalid_numeric_anomalies,
        "numeric_columns": numeric_cols,
        "categorical_columns": categorical_cols,
        "sample_rows": json_safe_records(work_df[target_cols].head(3)),
    }
    context["inspection"] = result
    return result


def _merge_unique(existing: List[str], incoming: List[str]) -> List[str]:
    seen = set(existing)
    merged = list(existing)
    for item in incoming:
        if item not in seen:
            seen.add(item)
            merged.append(item)
    return merged


def _is_task_scoped_filter(
    task: Dict[str, Any],
    directives: Dict[str, Any],
    context: Dict[str, Any],
) -> bool:
    """
    Distinguish a task-local subset filter (e.g. an anomaly/subset check in an otherwise
    unfiltered multi-task plan) from a workflow-wide dataset filter.
    """
    if not directives.get("filters"):
        return False
    plan_tasks = context.get("plan_tasks") or []
    if plan_tasks:
        report_has_filter = any(
            t.get("tool") == "report_generation"
            and bool((t.get("parameters") or {}).get("filters"))
            for t in plan_tasks
        )
        if report_has_filter:
            return False
        unfiltered_analysis = [
            t for t in plan_tasks
            if t.get("tool") == "csv_analysis"
            and t.get("id") != task.get("id")
            and not ((t.get("parameters") or {}).get("filters"))
        ]
        return bool(unfiltered_analysis)
    return bool(context.get("has_unfiltered_analysis"))


def _dim_columns(dim: str, df: pd.DataFrame) -> List[str]:
    """Resolve a 1D column name or canonical 'col_a × col_b' multi-column key to df columns."""
    if dim in df.columns:
        return [dim]
    if " × " in dim:
        parts = [p.strip() for p in dim.split(" × ") if p.strip()]
        resolved = [_resolve_column_name(df, p) for p in parts]
        if resolved:
            return resolved
    return [_resolve_column_name(df, dim)]


def _sort_breakdown_rows(
    rows: List[Dict[str, Any]],
    sort_by: Optional[str],
    sort_stat: Optional[str],
    sort_order: Optional[str],
    default_metric: Optional[str],
    derived_lookup: Optional[Dict[str, Optional[float]]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Deterministically sort breakdown rows placing missing/None values last regardless of sort order."""
    eff_order = sort_order if sort_order in ("asc", "desc") else "desc"
    is_asc = eff_order == "asc"
    eff_stat = sort_stat if sort_stat in ("sum", "mean", "median", "min", "max", "count") else "sum"

    # Determine target key for metadata & extraction
    mode = "metric"
    eff_by = sort_by or default_metric
    if derived_lookup is not None and sort_by:
        mode = "derived"
        eff_stat = "value"
    elif sort_by == "count" or (sort_stat == "count" and sort_by is None):
        mode = "count"
        eff_by = "count"
        eff_stat = "count"

    valid_items: List[Tuple[float, Dict[str, Any]]] = []
    null_items: List[Dict[str, Any]] = []

    for row in rows:
        raw_val: Any = None
        if mode == "derived" and derived_lookup is not None:
            raw_val = derived_lookup.get(row["group"])
        elif mode == "count":
            raw_val = row.get("count")
        elif eff_by:
            m_stats = (row.get("metrics") or {}).get(eff_by)
            if m_stats is not None:
                raw_val = m_stats.get(eff_stat)
            elif eff_by in row:
                raw_val = row.get(eff_by)

        if raw_val is None or (isinstance(raw_val, float) and (math.isnan(raw_val) or math.isinf(raw_val))):
            null_items.append(row)
        else:
            valid_items.append((float(raw_val), row))

    if eff_by:
        valid_items.sort(key=lambda item: (item[0] if is_asc else -item[0], str(item[1].get("group", ""))))
        ordered = [item[1] for item in valid_items] + null_items
    else:
        ordered = list(rows)

    meta = {
        "sort_by": eff_by,
        "sort_stat": eff_stat if eff_by else None,
        "sort_order": eff_order if eff_by else None,
    }
    return ordered, meta


def _sort_simple_metric_rows(
    rows: List[Dict[str, Any]],
    value_key: str,
    sort_order: Optional[str],
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Sort rows containing a scalar numeric value_key while keeping None values last."""
    eff_order = sort_order if sort_order in ("asc", "desc") else "desc"
    is_asc = eff_order == "asc"
    valid_items: List[Tuple[float, Dict[str, Any]]] = []
    null_items: List[Dict[str, Any]] = []
    for r in rows:
        v = r.get(value_key)
        if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
            null_items.append(r)
        else:
            valid_items.append((float(v), r))
    valid_items.sort(key=lambda item: (item[0] if is_asc else -item[0], str(item[1].get("group", ""))))
    ordered = [item[1] for item in valid_items] + null_items
    if limit is not None and limit > 0:
        ordered = ordered[:limit]
    return ordered


def run_csv_analysis(
    df: Optional[pd.DataFrame],
    task: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Plan-driven deterministic Pandas statistical summaries, 1D/multi-column group-bys,
    sorting/top-N limits, categorical distributions, and anomaly checks.
    Supports both workflow-global filters and task-scoped subset filters without
    corrupting cumulative unfiltered summaries/breakdowns.
    """
    df = _require_valid_dataframe(df, "csv_analysis")
    work_df, invalid_numeric_anomalies = _prepare_working_dataframe(df)
    directives = _resolve_task_directives(work_df, task, context)

    scoped_filter_only = _is_task_scoped_filter(task, directives, context)
    if scoped_filter_only:
        active_filters = directives["filters"]
    else:
        if directives["filters"]:
            context["active_filters"] = directives["filters"]
        active_filters = directives["filters"] or context.get("active_filters") or []
        if not active_filters:
            context["has_unfiltered_analysis"] = True

    work_df = _apply_task_filters(work_df, active_filters)

    numeric_cols = work_df.select_dtypes(include=[np.number]).columns.tolist()
    non_id_numeric = [c for c in numeric_cols if not _is_identifier_like(c)]

    has_explicit_params = task.get("parameters") is not None
    requested_task_metrics = list(directives["metrics"])
    requested_task_dimensions = list(directives["group_by"])
    requested_combo_keys = [" × ".join(combo) for combo in directives["group_combinations"]]
    requested_all_dims = _merge_unique(requested_task_dimensions, requested_combo_keys)

    task_text_lower = f"{task.get('name', '')} {task.get('description', '')} {task.get('expected_output', '')}".lower()
    text_asks_numeric_ops = any(
        kw in task_text_lower for kw in ("sum", "total", "mean", "average", "avg", "median", "min", "max", "outlier")
    )
    is_categorical_count_only = (
        has_explicit_params
        and bool(requested_all_dims)
        and not requested_task_metrics
        and (
            (bool(directives["operations"]) and set(directives["operations"]).issubset({"count", "share_percent"}))
            or (not directives["operations"] and not text_asks_numeric_ops)
        )
    )

    if requested_task_metrics:
        context["plan_metrics"] = _merge_unique(context.get("plan_metrics", []), requested_task_metrics)
    elif not context.get("plan_metrics") and not is_categorical_count_only and not scoped_filter_only:
        context["plan_metrics"] = list(non_id_numeric or numeric_cols)

    # For a task-scoped filtered subtask, keep context["analysis"] unfiltered and analyze only task metrics/dims
    if scoped_filter_only:
        task_target_metrics = list(requested_task_metrics or context.get("plan_metrics") or non_id_numeric or numeric_cols)
        dims_to_compute = list(requested_all_dims)
        dim_metrics_local: Dict[str, List[str]] = {
            dim: ([] if is_categorical_count_only else (requested_task_metrics or task_target_metrics))
            for dim in dims_to_compute
        }
    else:
        task_target_metrics = list(
            context.get("plan_metrics") or ([] if is_categorical_count_only else (non_id_numeric or numeric_cols))
        )
        dimension_metrics: Dict[str, List[str]] = dict(context.get("dimension_metrics") or {})
        if requested_all_dims:
            target_dimensions = _merge_unique(context.get("plan_dimensions", []), requested_all_dims)
            if is_categorical_count_only:
                for dim in requested_all_dims:
                    dimension_metrics.setdefault(dim, [])
            else:
                dims_metrics = requested_task_metrics or task_target_metrics
                for dim in requested_all_dims:
                    dimension_metrics[dim] = _merge_unique(dimension_metrics.get(dim, []), dims_metrics)
            dims_to_compute = list(requested_all_dims)
        elif has_explicit_params:
            # Explicit ungrouped task (group_by=[]): keep existing plan_dimensions metadata without re-running breakdowns
            target_dimensions = list(context.get("plan_dimensions") or [])
            if not target_dimensions and context.get("has_explicit_plan_parameters"):
                resolved_explicit: List[str] = []
                for d in (context.get("explicit_plan_dimensions") or []):
                    cols = _dim_columns(d, work_df)
                    resolved_explicit.append(" × ".join(cols) if len(cols) > 1 else cols[0])
                target_dimensions = resolved_explicit
            # Compute fallback breakdowns only if called by calculator/report with no prior breakdowns at all
            dims_to_compute = (
                list(target_dimensions)
                if task.get("tool") != "csv_analysis" and not context.get("analysis")
                else []
            )
        elif context.get("plan_dimensions"):
            target_dimensions = list(context["plan_dimensions"])
            dims_to_compute = list(target_dimensions)
        elif context.get("has_explicit_plan_parameters"):
            resolved_explicit = []
            for d in (context.get("explicit_plan_dimensions") or []):
                cols = _dim_columns(d, work_df)
                resolved_explicit.append(" × ".join(cols) if len(cols) > 1 else cols[0])
            target_dimensions = resolved_explicit
            dims_to_compute = list(target_dimensions)
        else:
            auto_cats = [
                c for c in work_df.columns
                if c not in numeric_cols
                and not _is_identifier_like(c)
                and "date" not in c.lower()
                and 1 < work_df[c].nunique(dropna=True) <= 25
            ]
            if not auto_cats:
                auto_cats = [
                    c for c in work_df.columns
                    if c not in numeric_cols
                    and not _is_identifier_like(c)
                    and 1 <= work_df[c].nunique(dropna=True) <= 25
                ]
            target_dimensions = auto_cats[:3]
            for dim in target_dimensions:
                dimension_metrics[dim] = _merge_unique(dimension_metrics.get(dim, []), task_target_metrics)
            dims_to_compute = list(target_dimensions)

        context["plan_dimensions"] = target_dimensions
        context["dimension_metrics"] = dimension_metrics
        dim_metrics_local = dimension_metrics

    # Summary: strictly analyze ONLY requested metrics (no automatic unrequested complementary columns)
    summary_cols = list(task_target_metrics)
    total_filtered_rows = int(len(work_df))
    numeric_summary: Dict[str, Dict[str, Any]] = {}
    for col in summary_cols:
        series = work_df[col].dropna()
        if series.empty:
            continue
        non_null_cnt = int(len(series))
        numeric_summary[col] = {
            "count": non_null_cnt,
            "non_null_count": non_null_cnt,
            "missing_count": total_filtered_rows - non_null_cnt,
            "sum": _safe_float(series.sum()),
            "mean": _safe_float(series.mean()),
            "median": _safe_float(series.median()),
            "min": _safe_float(series.min()),
            "max": _safe_float(series.max()),
            "std": _safe_float(series.std()) if len(series) > 1 else 0.0,
        }

    requested_summary = {
        m: numeric_summary[m]
        for m in (requested_task_metrics or task_target_metrics)
        if m in numeric_summary
    }
    complementary_metrics: List[str] = []
    complementary_summary: Dict[str, Dict[str, Any]] = {}

    primary_metric = _pick_primary_metric_column(work_df, preferred_metrics=task_target_metrics)

    multi_metric_breakdowns: Dict[str, List[Dict[str, Any]]] = {}
    grouped_breakdowns: Dict[str, List[Dict[str, Any]]] = {}
    categorical_distributions: Dict[str, List[Dict[str, Any]]] = {}
    untruncated_grouped_sums: Dict[str, Dict[str, float]] = {}
    sort_metadata: Dict[str, Dict[str, Any]] = {} if scoped_filter_only else dict(context.get("sort_metadata") or {})

    # Inherit any prior sorting hints or update from this task when this task carries sorting
    if not scoped_filter_only and (
        directives["sort_by"] or directives["sort_stat"] or directives["sort_order"] or directives["limit"] is not None
    ):
        context["sort_directives"] = {
            "sort_by": directives["sort_by"],
            "sort_stat": directives["sort_stat"],
            "sort_order": directives["sort_order"],
            "limit": directives["limit"],
        }
    active_sort = {
        "sort_by": directives["sort_by"] if scoped_filter_only else (directives["sort_by"] or (context.get("sort_directives") or {}).get("sort_by")),
        "sort_stat": directives["sort_stat"] if scoped_filter_only else (directives["sort_stat"] or (context.get("sort_directives") or {}).get("sort_stat")),
        "sort_order": directives["sort_order"] if scoped_filter_only else (directives["sort_order"] or (context.get("sort_directives") or {}).get("sort_order")),
        "limit": directives["limit"] if (scoped_filter_only or directives["limit"] is not None) else (context.get("sort_directives") or {}).get("limit"),
    }

    if total_filtered_rows > 0 and dims_to_compute:
        for dim in dims_to_compute:
            dim_cols = _dim_columns(dim, work_df)
            dim_metric_list = dim_metrics_local.get(dim)
            if dim_metric_list is None:
                dim_metric_list = task_target_metrics

            if dim_metric_list:
                dim_primary = _pick_primary_metric_column(work_df, preferred_metrics=dim_metric_list) or primary_metric
                groupby_arg: Any = dim_cols[0] if len(dim_cols) == 1 else dim_cols
                grouped_obj = work_df.groupby(groupby_arg, dropna=False)
                records_by_group: List[Dict[str, Any]] = []
                for group_val, grp_df in grouped_obj:
                    if len(dim_cols) > 1 and isinstance(group_val, tuple):
                        group_label = " | ".join(
                            str(v) if not pd.isna(v) else "Missing" for v in group_val
                        )
                    else:
                        group_label = str(group_val) if not pd.isna(group_val) else "Missing"

                    metrics_map: Dict[str, Dict[str, Any]] = {}
                    for m in dim_metric_list:
                        s = grp_df[m].dropna()
                        non_null_g = int(len(s))
                        metrics_map[m] = {
                            "count": non_null_g,
                            "non_null_count": non_null_g,
                            "missing_count": int(len(grp_df) - non_null_g),
                            "sum": _safe_float(s.sum()) if not s.empty else 0.0,
                            "mean": _safe_float(s.mean()) if not s.empty else None,
                            "median": _safe_float(s.median()) if not s.empty else None,
                            "min": _safe_float(s.min()) if not s.empty else None,
                            "max": _safe_float(s.max()) if not s.empty else None,
                        }
                    records_by_group.append({
                        "group": group_label,
                        "count": int(len(grp_df)),
                        "metrics": metrics_map,
                    })

                untruncated_grouped_sums[dim] = {
                    m: round(
                        sum(float((r["metrics"].get(m) or {}).get("sum") or 0.0) for r in records_by_group),
                        2,
                    )
                    for m in dim_metric_list
                }

                eff_sort_by = active_sort["sort_by"]
                derived_lookup = None
                existing_derived = (context.get("derived_results") or {}).get(eff_sort_by) if eff_sort_by else None
                if existing_derived and dim in (existing_derived.get("by_dimension") or {}):
                    derived_lookup = {
                        item["group"]: item.get("value")
                        for item in existing_derived["by_dimension"][dim]
                    }
                elif eff_sort_by and eff_sort_by != "count" and eff_sort_by not in dim_metric_list:
                    eff_sort_by = dim_primary

                sorted_rows, dim_sort_meta = _sort_breakdown_rows(
                    records_by_group,
                    sort_by=eff_sort_by,
                    sort_stat=active_sort["sort_stat"],
                    sort_order=active_sort["sort_order"],
                    default_metric=dim_primary,
                    derived_lookup=derived_lookup,
                )
                total_groups = len(sorted_rows)
                lim = active_sort["limit"]
                if lim is not None and lim > 0:
                    sorted_rows = sorted_rows[:lim]
                dim_sort_meta["limit"] = lim
                dim_sort_meta["total_groups"] = total_groups
                dim_sort_meta["displayed_groups"] = len(sorted_rows)
                sort_metadata[dim] = dim_sort_meta

                multi_metric_breakdowns[dim] = sorted_rows
                if dim_primary and dim_primary in dim_metric_list:
                    grouped_breakdowns[dim] = [
                        {
                            "group": r["group"],
                            "count": r["count"],
                            "sum": r["metrics"][dim_primary]["sum"],
                            "mean": r["metrics"][dim_primary]["mean"],
                        }
                        for r in sorted_rows
                    ]
            else:
                groupby_arg = dim_cols[0] if len(dim_cols) == 1 else dim_cols
                counts_series = work_df.groupby(groupby_arg, dropna=False).size()
                cat_rows: List[Dict[str, Any]] = []
                for group_val, cnt in counts_series.items():
                    if len(dim_cols) > 1 and isinstance(group_val, tuple):
                        g_label = " | ".join(
                            str(v) if not pd.isna(v) else "Missing" for v in group_val
                        )
                    else:
                        g_label = str(group_val) if not pd.isna(group_val) else "Missing"
                    cat_rows.append({
                        "group": g_label,
                        "count": int(cnt),
                        "share_percent": round((int(cnt) / total_filtered_rows) * 100.0, 2) if total_filtered_rows > 0 else 0.0,
                    })
                lim = active_sort["limit"]
                cat_rows = _sort_simple_metric_rows(cat_rows, "count", active_sort["sort_order"], limit=lim)
                sort_metadata[dim] = {
                    "sort_by": "count",
                    "sort_stat": "count",
                    "sort_order": active_sort["sort_order"] or "desc",
                    "limit": lim,
                }
                categorical_distributions[dim] = cat_rows

    # Deterministic anomaly checks with business row identifiers
    id_col = _pick_row_identifier_column(work_df)
    anomalies: List[Dict[str, Any]] = list(invalid_numeric_anomalies)
    iqr_checks: List[Dict[str, Any]] = []
    for col in summary_cols:
        series = work_df[col].dropna()
        if series.empty:
            continue
        neg_mask = series < 0
        neg_count = int(neg_mask.sum())
        if neg_count > 0:
            neg_rows = work_df.loc[series[neg_mask].index]
            neg_details = [
                {
                    "row_identifier": str(r[id_col]) if id_col else f"row_{int(idx) + 1}",
                    "identifier_column": id_col or "row_number",
                    "row_index": int(idx) + 1,
                    "value": _safe_float(r[col], 4),
                }
                for idx, r in neg_rows.head(15).iterrows()
            ]
            anomalies.append({
                "type": "negative_values",
                "column": col,
                "scope": "requested" if col in task_target_metrics else "complementary",
                "count": neg_count,
                "identifier_column": id_col or "row_number",
                "affected_rows": neg_details,
                "truncated": neg_count > 15,
            })
        if not _is_identifier_like(col):
            scope = "requested" if col in task_target_metrics else "complementary"
            if len(series) < 4:
                iqr_checks.append({
                    "column": col, "scope": scope, "status": "not_evaluated",
                    "reason": "insufficient_values", "count": 0,
                })
                continue

            q1 = float(series.quantile(0.25))
            q3 = float(series.quantile(0.75))
            iqr = q3 - q1
            if iqr <= 0:
                iqr_checks.append({
                    "column": col, "scope": scope, "status": "not_evaluated",
                    "reason": "zero_iqr", "count": 0,
                    "lower_bound": round(q1, 2), "upper_bound": round(q3, 2),
                })
                continue

            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr
            outliers = series[(series < lower) | (series > upper)]
            iqr_checks.append({
                "column": col, "scope": scope,
                "status": "outliers_found" if len(outliers) else "no_outliers",
                "count": int(len(outliers)),
                "lower_bound": round(lower, 2), "upper_bound": round(upper, 2),
            })
            if len(outliers) > 0:
                outlier_rows = work_df.loc[outliers.index]
                outlier_details = [
                    {
                        "row_identifier": str(r[id_col]) if id_col else f"row_{int(idx) + 1}",
                        "identifier_column": id_col or "row_number",
                        "row_index": int(idx) + 1,
                        "value": _safe_float(r[col], 4),
                    }
                    for idx, r in outlier_rows.head(15).iterrows()
                ]
                anomalies.append({
                    "type": "iqr_outliers", "column": col, "scope": scope,
                    "count": int(len(outliers)),
                    "lower_bound": round(lower, 2), "upper_bound": round(upper, 2),
                    "identifier_column": id_col or "row_number",
                    "outliers": outlier_details, "truncated": len(outliers) > 15,
                })

    if scoped_filter_only:
        scoped_result = {
            "primary_metric": primary_metric,
            "filtered_row_count": total_filtered_rows,
            "source_row_count": int(len(df)),
            "filters_applied": active_filters,
            "filter_scope": "task_only",
            "requested_metrics": requested_task_metrics,
            "requested_dimensions": requested_all_dims,
            "target_metrics": task_target_metrics,
            "target_dimensions": dims_to_compute,
            "requested_summary": requested_summary,
            "numeric_summary": numeric_summary,
            "multi_metric_breakdowns": multi_metric_breakdowns,
            "grouped_breakdowns": grouped_breakdowns,
            "categorical_distributions": categorical_distributions,
            "iqr_checks": iqr_checks,
            "anomalies": anomalies,
        }
        if total_filtered_rows == 0:
            scoped_result["notice"] = "No rows matched the task filter criteria."
        context.setdefault("scoped_analyses", []).append({
            "task_name": task.get("name", "Filtered Subtask"),
            "filters": active_filters,
            "matched_rows": total_filtered_rows,
            "source_rows": int(len(df)),
        })
        # Refresh plan_metrics / requested scope inside existing global analysis without altering global row counts or breakdowns
        prev = context.get("analysis")
        if isinstance(prev, dict) and prev:
            all_plan_metrics = list(context.get("plan_metrics") or prev.get("target_metrics") or [])
            prev_summary = prev.get("numeric_summary") or {}
            prev["target_metrics"] = all_plan_metrics
            prev["requested_summary"] = {m: prev_summary[m] for m in all_plan_metrics if m in prev_summary}
            prev["complementary_metrics"] = [c for c in (prev.get("complementary_metrics") or []) if c not in all_plan_metrics]
            prev["complementary_summary"] = {
                c: prev_summary[c] for c in prev["complementary_metrics"] if c in prev_summary
            }
            for chk in (prev.get("iqr_checks") or []):
                if chk.get("column") in all_plan_metrics:
                    chk["scope"] = "requested"
            for a in (prev.get("anomalies") or []):
                if a.get("column") in all_plan_metrics:
                    a["scope"] = "requested"
        return scoped_result

    # Merge unfiltered analysis cumulatively into context["analysis"] so separate tasks
    # (e.g. Task 3 region, Task 6 status, Task 7 outliers) combine cleanly without overwriting prior dimensions.
    prev = context.get("analysis") or {}
    merged_plan_metrics = list(context.get("plan_metrics") or task_target_metrics)
    merged_numeric_summary = {**(prev.get("numeric_summary") or {}), **numeric_summary}
    merged_requested_summary = {
        m: merged_numeric_summary[m] for m in merged_plan_metrics if m in merged_numeric_summary
    }
    merged_complementary_metrics = [c for c in non_id_numeric if c not in merged_plan_metrics]
    merged_complementary_summary = {
        c: merged_numeric_summary[c] for c in merged_complementary_metrics if c in merged_numeric_summary
    }

    merged_multi = {**(prev.get("multi_metric_breakdowns") or {}), **multi_metric_breakdowns}
    merged_grouped = {**(prev.get("grouped_breakdowns") or {}), **grouped_breakdowns}
    merged_untrunc = {**(prev.get("untruncated_grouped_sums") or {}), **untruncated_grouped_sums}
    merged_cat = {**(prev.get("categorical_distributions") or {}), **categorical_distributions}
    for d in multi_metric_breakdowns:
        merged_cat.pop(d, None)
    for d in categorical_distributions:
        merged_multi.pop(d, None)
        merged_grouped.pop(d, None)
        merged_untrunc.pop(d, None)

    iqr_by_col: Dict[str, Dict[str, Any]] = {}
    for chk in list(prev.get("iqr_checks") or []) + iqr_checks:
        col = chk["column"]
        entry = dict(chk)
        if col in merged_plan_metrics:
            entry["scope"] = "requested"
        iqr_by_col[col] = entry
    merged_iqr = list(iqr_by_col.values())

    anom_by_key: Dict[Tuple[Any, Any], Dict[str, Any]] = {}
    for a in list(prev.get("anomalies") or []) + anomalies:
        key = (a.get("type"), a.get("column"))
        entry = dict(a)
        if entry.get("column") in merged_plan_metrics:
            entry["scope"] = "requested"
        anom_by_key[key] = entry
    merged_anomalies = list(anom_by_key.values())

    merged_primary = _pick_primary_metric_column(work_df, preferred_metrics=merged_plan_metrics) or primary_metric
    context["sort_metadata"] = sort_metadata

    result = {
        "primary_metric": merged_primary,
        "filtered_row_count": total_filtered_rows,
        "source_row_count": int(len(df)),
        "filters_applied": active_filters,
        "requested_metrics": requested_task_metrics,
        "requested_dimensions": requested_all_dims,
        "target_metrics": merged_plan_metrics,
        "target_dimensions": context.get("plan_dimensions") or [],
        "dimension_metrics": context.get("dimension_metrics") or {},
        "requested_summary": merged_requested_summary,
        "complementary_metrics": merged_complementary_metrics,
        "complementary_summary": merged_complementary_summary,
        "numeric_summary": merged_numeric_summary,
        "multi_metric_breakdowns": merged_multi,
        "grouped_breakdowns": merged_grouped,
        "untruncated_grouped_sums": merged_untrunc,
        "sort_metadata": sort_metadata,
        "categorical_distributions": merged_cat,
        "iqr_checks": merged_iqr,
        "anomalies": merged_anomalies,
    }
    if total_filtered_rows == 0 and active_filters:
        result["notice"] = "No rows matched the active filter criteria."
    context["analysis"] = result
    return result


def _compute_single_derived_metric(
    df: pd.DataFrame,
    spec: Dict[str, Any],
    dimensions: List[str],
    sort_order: Optional[str] = None,
    limit: Optional[int] = None,
) -> Dict[str, Any]:
    """Compute a derived metric (ratio, weighted_avg, sum, mean, etc.) using paired non-null rows."""
    name = spec["name"]
    op = spec["operation"]
    num = spec.get("numerator")
    den = spec.get("denominator")
    col = spec.get("column")

    global_value: Optional[float] = None
    warnings: List[str] = []
    by_dimension: Dict[str, List[Dict[str, Any]]] = {}

    if op in ("ratio", "weighted_avg"):
        paired_global = df[[num, den]].dropna() if not df.empty else df[[num, den]]
        excluded_global = len(df) - len(paired_global)
        if excluded_global > 0:
            warnings.append(
                f"Excluded {excluded_global} row(s) with missing '{num}' or '{den}' when computing '{name}'."
            )
        num_sum = float(paired_global[num].sum()) if not paired_global.empty else 0.0
        den_sum = float(paired_global[den].sum()) if not paired_global.empty else 0.0
        if den_sum == 0:
            warnings.append(f"Zero denominator for '{name}' ({num} / {den}) globally.")
            global_value = None
        else:
            raw = num_sum / den_sum
            global_value = round(raw, 2) if abs(raw) >= 1 else round(raw, 4)

        for dim in dimensions:
            dim_cols = _dim_columns(dim, df)
            groupby_arg: Any = dim_cols[0] if len(dim_cols) == 1 else dim_cols
            dim_rows: List[Dict[str, Any]] = []
            for group_val, grp_df in df.groupby(groupby_arg, dropna=False):
                if len(dim_cols) > 1 and isinstance(group_val, tuple):
                    g_label = " | ".join(str(v) if not pd.isna(v) else "Missing" for v in group_val)
                else:
                    g_label = str(group_val) if not pd.isna(group_val) else "Missing"
                paired_grp = grp_df[[num, den]].dropna()
                g_num = float(paired_grp[num].sum()) if not paired_grp.empty else 0.0
                g_den = float(paired_grp[den].sum()) if not paired_grp.empty else 0.0
                if paired_grp.empty or g_den == 0:
                    if not paired_grp.empty:
                        warnings.append(f"Zero denominator for '{name}' in {dim}='{g_label}'.")
                    g_val = None
                else:
                    g_raw = g_num / g_den
                    g_val = round(g_raw, 2) if abs(g_raw) >= 1 else round(g_raw, 4)
                dim_rows.append({
                    "group": g_label,
                    "paired_count": int(len(paired_grp)),
                    "numerator_sum": round(g_num, 2),
                    "denominator_sum": round(g_den, 2),
                    "value": g_val,
                })
            by_dimension[dim] = _sort_simple_metric_rows(dim_rows, "value", sort_order, limit=limit)
    else:
        target = col or num
        if not target and op != "count":
            raise ValueError(f"Derived metric '{name}' with operation '{op}' requires a valid column.")

        def _agg_series(frame: pd.DataFrame) -> Optional[float]:
            if op == "count":
                return float(len(frame))
            s = frame[target].dropna()
            if s.empty:
                return None
            if op == "sum":
                return _safe_float(s.sum())
            if op == "mean":
                return _safe_float(s.mean())
            if op == "median":
                return _safe_float(s.median())
            if op == "min":
                return _safe_float(s.min())
            if op == "max":
                return _safe_float(s.max())
            return None

        global_value = _agg_series(df)
        for dim in dimensions:
            dim_cols = _dim_columns(dim, df)
            groupby_arg = dim_cols[0] if len(dim_cols) == 1 else dim_cols
            dim_rows = []
            for group_val, grp_df in df.groupby(groupby_arg, dropna=False):
                if len(dim_cols) > 1 and isinstance(group_val, tuple):
                    g_label = " | ".join(str(v) if not pd.isna(v) else "Missing" for v in group_val)
                else:
                    g_label = str(group_val) if not pd.isna(group_val) else "Missing"
                dim_rows.append({"group": g_label, "value": _agg_series(grp_df)})
            by_dimension[dim] = _sort_simple_metric_rows(dim_rows, "value", sort_order, limit=limit)

    return {
        "name": name,
        "operation": op,
        "numerator": num,
        "denominator": den,
        "column": col,
        "global_value": global_value,
        "by_dimension": by_dimension,
        "warnings": warnings,
    }


def run_calculator(
    df: Optional[pd.DataFrame],
    task: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Plan-driven deterministic Python/Pandas KPI & derived formula calculations
    with non-null denominators, multi-metric support, and zero-division guards.
    """
    df = _require_valid_dataframe(df, "calculator")
    work_df, _ = _prepare_working_dataframe(df)
    directives = _resolve_task_directives(work_df, task, context)

    if directives["filters"]:
        context["active_filters"] = directives["filters"]
    active_filters = directives["filters"] or context.get("active_filters") or []

    # Ensure analysis exists first without overriding explicit plan metrics/dimensions
    if directives["metrics"]:
        context["plan_metrics"] = _merge_unique(context.get("plan_metrics", []), directives["metrics"])
    requested_combo_keys = [" × ".join(combo) for combo in directives["group_combinations"]]
    requested_all_dims = _merge_unique(directives["group_by"], requested_combo_keys)
    if requested_all_dims:
        context["plan_dimensions"] = _merge_unique(context.get("plan_dimensions", []), requested_all_dims)

    analysis = context.get("analysis") or run_csv_analysis(df, task, context)
    work_df = _apply_task_filters(work_df, active_filters)

    target_metrics = _merge_unique(context.get("plan_metrics", []), analysis.get("target_metrics", []))
    target_dimensions = _merge_unique(context.get("plan_dimensions", []), analysis.get("target_dimensions", []))
    primary_metric = _pick_primary_metric_column(work_df, preferred_metrics=target_metrics)
    row_count = int(len(work_df))

    kpis: Dict[str, Any] = {
        "total_records": row_count,
    }

    # Global totals & averages for ALL target metrics using non-null counts as denominator
    metric_totals: Dict[str, Dict[str, Any]] = {}
    for m in target_metrics:
        if m not in work_df.columns:
            continue
        s = work_df[m].dropna()
        non_null_cnt = int(len(s))
        missing_cnt = row_count - non_null_cnt
        total_m = float(s.sum()) if non_null_cnt > 0 else 0.0
        mean_m = round(total_m / non_null_cnt, 2) if non_null_cnt > 0 else None
        metric_totals[m] = {
            "sum": round(total_m, 2),
            "mean": mean_m,
            "count": non_null_cnt,
            "non_null_count": non_null_cnt,
            "missing_count": missing_cnt,
        }
        kpis[f"total_{m}"] = round(total_m, 2)
        kpis[f"average_{m}_per_record"] = mean_m

    # Execute explicit or text-inferred derived metrics FIRST so sorting/reporting can use them
    eff_sort_by = directives["sort_by"] or (context.get("sort_directives") or {}).get("sort_by")
    eff_sort_stat = directives["sort_stat"] or (context.get("sort_directives") or {}).get("sort_stat")
    eff_sort_order = directives["sort_order"] or (context.get("sort_directives") or {}).get("sort_order")
    eff_limit = directives["limit"] if directives["limit"] is not None else (context.get("sort_directives") or {}).get("limit")

    derived_results: Dict[str, Any] = dict(context.get("derived_results") or {})
    derived_kpis: Dict[str, Any] = {}
    calc_dims = requested_all_dims or target_dimensions
    for spec in directives["derived_metrics"]:
        computed = _compute_single_derived_metric(
            work_df,
            spec,
            calc_dims,
            sort_order=eff_sort_order,
            limit=eff_limit,
        )
        derived_results[computed["name"]] = computed
        if computed["global_value"] is not None:
            kpis[computed["name"]] = computed["global_value"]
            derived_kpis[computed["name"]] = computed["global_value"]
            # Generic alias for weighted_avg or volume-weighted ratios when computed
            den_col = (computed.get("denominator") or "").lower()
            if (
                "weighted_avg_unit_value" not in kpis
                and computed.get("operation") in ("weighted_avg", "ratio")
                and any(kw in den_col for kw in ("unit", "qty", "quantity"))
            ):
                kpis["weighted_avg_unit_value"] = computed["global_value"]

    # If calculator introduces sort_by referencing a derived metric (or explicit sort/limit),
    # reorder multi_metric_breakdowns/grouped_breakdowns cleanly while preserving untruncated_grouped_sums.
    if (eff_sort_by in derived_results or directives["sort_by"] or directives["sort_order"] or directives["limit"] is not None) and analysis.get("multi_metric_breakdowns"):
        dim_metrics_map = analysis.get("dimension_metrics") or {}
        sort_metadata = dict(analysis.get("sort_metadata") or context.get("sort_metadata") or {})
        for dim, rows in list(analysis["multi_metric_breakdowns"].items()):
            dim_metric_list = dim_metrics_map.get(dim) or target_metrics
            dim_primary = _pick_primary_metric_column(work_df, preferred_metrics=dim_metric_list) or primary_metric
            derived_lookup = None
            if eff_sort_by in derived_results and dim in (derived_results[eff_sort_by].get("by_dimension") or {}):
                derived_lookup = {
                    item["group"]: item.get("value")
                    for item in derived_results[eff_sort_by]["by_dimension"][dim]
                }
            target_sort_by = eff_sort_by if (derived_lookup is not None or eff_sort_by == "count" or eff_sort_by in dim_metric_list) else dim_primary
            reordered, meta = _sort_breakdown_rows(
                rows,
                sort_by=target_sort_by,
                sort_stat=eff_sort_stat,
                sort_order=eff_sort_order,
                default_metric=dim_primary,
                derived_lookup=derived_lookup,
            )
            if eff_limit is not None and eff_limit > 0:
                reordered = reordered[:eff_limit]
            meta["limit"] = eff_limit
            sort_metadata[dim] = meta
            analysis["multi_metric_breakdowns"][dim] = reordered
            if dim_primary and dim_primary in dim_metric_list:
                analysis.setdefault("grouped_breakdowns", {})[dim] = [
                    {
                        "group": r["group"],
                        "count": r["count"],
                        "sum": r["metrics"][dim_primary]["sum"],
                        "mean": r["metrics"][dim_primary]["mean"],
                    }
                    for r in reordered
                ]
        analysis["sort_metadata"] = sort_metadata
        context["sort_metadata"] = sort_metadata

    # Category shares: explicitly separate record/headcount share (%) from metric total share (%)
    if primary_metric and primary_metric in work_df.columns:
        shares: Dict[str, List[Dict[str, Any]]] = {}
        dim_metrics_map = analysis.get("dimension_metrics") or {}
        for dim, rows in analysis.get("grouped_breakdowns", {}).items():
            dim_metric_list = dim_metrics_map.get(dim) or target_metrics
            dim_metric = _pick_primary_metric_column(work_df, preferred_metrics=dim_metric_list) or primary_metric
            total_val = float(work_df[dim_metric].dropna().sum()) if dim_metric and dim_metric in work_df.columns else 0.0
            dim_shares: List[Dict[str, Any]] = []
            for entry in rows:
                entry_sum = float(entry.get("sum") or 0.0)
                rec_count = int(entry["count"])
                record_pct = round((rec_count / row_count) * 100.0, 2) if row_count > 0 else 0.0
                metric_pct = round((entry_sum / total_val) * 100.0, 2) if total_val != 0 else 0.0
                dim_shares.append({
                    "group": entry["group"],
                    "count": rec_count,
                    "record_count": rec_count,
                    "record_share_percent": record_pct,
                    "metric": dim_metric,
                    "value": round(entry_sum, 2),
                    "mean": entry.get("mean"),
                    "metric_share_percent": metric_pct,
                })
            shares[dim] = dim_shares
        kpis["category_shares"] = shares
    if analysis.get("categorical_distributions"):
        kpis["categorical_shares"] = analysis["categorical_distributions"]
        if not (primary_metric and primary_metric in work_df.columns):
            kpis["notice"] = "No numeric columns found; computed deterministic categorical shares."

    requested_kpis: Dict[str, Any] = {
        **{
            f"total_{m}": kpis[f"total_{m}"]
            for m in (directives["metrics"] or target_metrics)
            if f"total_{m}" in kpis
        },
        **{
            f"average_{m}_per_record": kpis[f"average_{m}_per_record"]
            for m in (directives["metrics"] or target_metrics)
            if f"average_{m}_per_record" in kpis
        },
        **derived_kpis,
    }
    complementary_kpis: Dict[str, Any] = {
        k: v
        for k, v in kpis.items()
        if k not in requested_kpis and k != "category_shares"
    }

    context["derived_results"] = derived_results
    result = {
        "primary_metric": primary_metric,
        "filtered_row_count": row_count,
        "metric_totals": metric_totals,
        "requested_kpis": requested_kpis,
        "complementary_kpis": complementary_kpis,
        "kpis": kpis,
        "derived_results": derived_results,
    }
    context["calculations"] = result
    return result


def run_report_generation(
    df: Optional[pd.DataFrame],
    task: Dict[str, Any],
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Compile verified plan-driven metrics, multi-metric dimension tables, derived formulas,
    filtered/sorted provenance, clear anomaly vs outlier separation, and qualitative synthesis.
    """
    df = _require_valid_dataframe(df, "report_generation")

    # Strict plan compliance: NEVER invoke csv_inspection, csv_analysis, or calculator implicitly.
    # Consume only results produced by explicitly approved and executed tasks.
    has_inspection = bool(context.get("inspection"))
    has_analysis = bool(context.get("analysis"))
    has_calculations = bool(context.get("calculations"))

    work_df, _ = _prepare_working_dataframe(df)
    active_filters = (context.get("analysis") or {}).get("filters_applied") or context.get("active_filters") or []
    work_df = _apply_task_filters(work_df, active_filters)

    inspection = context.get("inspection") or {}
    analysis = context.get("analysis") or {}
    calculations = context.get("calculations") or {}
    kpis = calculations.get("kpis", {})
    metric_totals = calculations.get("metric_totals", {})
    derived_results = context.get("derived_results") or calculations.get("derived_results") or {}
    primary_metric = analysis.get("primary_metric")
    target_metrics = analysis.get("target_metrics", [])
    target_dimensions = analysis.get("target_dimensions", [])
    dimension_metrics = analysis.get("dimension_metrics") or context.get("dimension_metrics") or {}
    complementary_summary = analysis.get("complementary_summary") or {}
    numeric_summary = analysis.get("numeric_summary", {})
    multi_metric_breakdowns = analysis.get("multi_metric_breakdowns", {})
    sort_metadata = analysis.get("sort_metadata") or context.get("sort_metadata") or {}

    # Allow report_generation task parameters to narrow displayed metrics/dimensions if specified
    report_directives = _resolve_task_directives(work_df, task, context)
    report_dims = _merge_unique(
        report_directives["group_by"],
        [" × ".join(c) for c in report_directives["group_combinations"]],
    )
    explicit_plan_dims = context.get("explicit_plan_dimensions") or []
    if report_dims:
        display_dimensions = report_dims
    elif context.get("has_explicit_plan_parameters") and explicit_plan_dims:
        display_dimensions = [d for d in target_dimensions if d in explicit_plan_dims] or explicit_plan_dims
    else:
        display_dimensions = target_dimensions
    display_metrics = report_directives["metrics"] or target_metrics

    objective = context.get("objective", "Dataset Analysis")
    workflow_name = context.get("workflow_name", "AutoFlow Workflow")

    source_row_count = inspection.get("source_row_count", len(df))
    row_count = analysis.get("filtered_row_count", inspection.get("row_count", len(work_df)))
    col_count = inspection.get("column_count", len(work_df.columns))

    row_label = (
        f"{row_count} (filtered from {source_row_count} source rows)"
        if active_filters and row_count != source_row_count
        else str(row_count)
    )
    missing_by_col = inspection.get("missing_values_by_column") or {}
    missing_detail = (
        " (" + ", ".join(f"`{c}`: {cnt}" for c, cnt in missing_by_col.items()) + ")"
        if missing_by_col
        else ""
    )
    dup_row_indices = inspection.get("duplicate_row_indices") or []
    dup_row_detail = (
        f" (sample 1-based row indices: {', '.join(str(i) for i in dup_row_indices[:10])})"
        if dup_row_indices
        else ""
    )

    lines: List[str] = [
        f"# {workflow_name} — Verified Execution Report",
        "",
        f"**Objective:** {objective}",
        "",
        "## 1. Dataset Overview",
    ]
    if not has_inspection:
        lines.append("- *Dataset inspection (`csv_inspection`) was not requested or executed in the approved plan.*")
        lines.append(f"- **Rows in dataset:** {row_label}")
    else:
        lines.extend([
            f"- **Rows processed:** {row_label}",
            f"- **Columns:** {col_count} ({', '.join(inspection.get('columns', list(work_df.columns)))})",
            f"- **Missing cells:** {inspection.get('total_missing_cells', 0)}{missing_detail}",
            f"- **Duplicate rows (exact whole-row duplicates):** {inspection.get('duplicate_rows', 0)}{dup_row_detail}",
        ])
    if active_filters:
        filter_notes = ", ".join(
            f"`{f['column']}` {f['operator']} `{f.get('value')}`" for f in active_filters
        )
        lines.append(f"- **Active plan filters:** {filter_notes}")
    for scoped in (context.get("scoped_analyses") or []):
        s_notes = ", ".join(
            f"`{f['column']}` {f['operator']} `{f.get('value')}`" for f in (scoped.get("filters") or [])
        )
        lines.append(
            f"- **Task-scoped filter (`{scoped.get('task_name')}` — {s_notes}):** "
            f"matched {scoped.get('matched_rows', 0)} of {scoped.get('source_rows', source_row_count)} source row(s) "
            f"(isolated to that subtask without filtering global metrics)."
        )

    for identifier_col, duplicate_info in (inspection.get("duplicate_identifiers") or {}).items():
        dup_vals = duplicate_info.get("duplicate_values") or []
        val_note = (
            " — repeated IDs: " + ", ".join(f"`{v}`" for v in dup_vals[:10])
            if dup_vals
            else ""
        )
        lines.append(
            f"- **Duplicate business identifiers (`{identifier_col}`):** "
            f"{duplicate_info.get('duplicate_count', 0)} duplicate entry/entries "
            f"(affected rows: {duplicate_info.get('affected_row_count', 0)}){val_note}"
        )

    lines.extend([
        "",
        "## 2. Verified Key Metrics (Deterministic Pandas)",
    ])

    if not has_analysis and not has_calculations:
        lines.append("- *No statistical analysis (`csv_analysis`) or KPI calculation (`calculator`) was requested or executed in the approved plan.*")

    if analysis.get("notice"):
        lines.append(f"- **Notice:** {analysis['notice']}")

    if target_metrics:
        for m in target_metrics:
            if f"total_{m}" in kpis:
                mt = metric_totals.get(m) or {}
                non_null_cnt = mt.get("non_null_count", row_count)
                missing_cnt = mt.get("missing_count", 0)
                avg_val = kpis.get(f"average_{m}_per_record")
                avg_str = f"{avg_val:,.2f}" if avg_val is not None else "N/A"
                if missing_cnt > 0:
                    denom_note = f"Mean across {non_null_cnt} non-null records ({missing_cnt} missing excluded): {avg_str}"
                else:
                    denom_note = f"Average per record: {avg_str}"
                lines.append(f"- **Total `{m}`:** {kpis[f'total_{m}']:,.2f} ({denom_note})")
    elif kpis.get("notice"):
        lines.append(f"- **Records:** {row_count} ({kpis['notice']})")

    for d_name, d_info in derived_results.items():
        if d_info.get("numerator") and d_info.get("denominator"):
            formula_note = f" (`{d_info['numerator']} / {d_info['denominator']}`)"
        elif d_info.get("column"):
            formula_note = f" (`{d_info.get('operation', 'calc')}({d_info['column']})`)"
        else:
            formula_note = ""

        if d_info.get("global_value") is not None:
            lines.append(f"- **Derived `{d_name}`{formula_note}:** {d_info['global_value']:,.2f}")
        else:
            lines.append(f"- **Derived `{d_name}`{formula_note}:** N/A (insufficient or zero-denominator rows)")
        for warn in (d_info.get("warnings") or [])[:3]:
            lines.append(f"  - *Note:* {warn}")

    if "weighted_avg_unit_value" in kpis and not any(
        any(kw in (d.get("denominator") or "").lower() for kw in ("unit", "qty", "quantity"))
        for d in derived_results.values()
    ):
        lines.append(
            f"- **Weighted average `{primary_metric}` per unit:** {kpis['weighted_avg_unit_value']:,.2f}"
        )

    if numeric_summary:
        requested_summary_cols = [m for m in display_metrics if m in numeric_summary]
        if requested_summary_cols:
            lines.append("")
            lines.append("### Plan-Requested Numeric Metrics Summary")
            if any(numeric_summary[c].get("missing_count", 0) > 0 for c in requested_summary_cols):
                lines.append("*Note: Count reflects non-null values; missing values are excluded from sums and averages.*")
            lines.append("| Column | Count | Sum | Mean | Median | Min | Max |")
            lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: |")
            for col in requested_summary_cols:
                stats = numeric_summary[col]
                lines.append(
                    f"| `{col}` | {stats['count']} | {stats['sum']:,.2f} | {stats['mean']:,.2f} | "
                    f"{stats['median']:,.2f} | {stats['min']:,.2f} | {stats['max']:,.2f} |"
                )

        if complementary_summary:
            lines.append("")
            lines.append("### Complementary Dataset Metrics (Global Synthesis)")
            lines.append("| Column | Count | Sum | Mean | Median | Min | Max |")
            lines.append("| :--- | ---: | ---: | ---: | ---: | ---: | ---: |")
            for col, stats in complementary_summary.items():
                lines.append(
                    f"| `{col}` | {stats['count']} | {stats['sum']:,.2f} | {stats['mean']:,.2f} | "
                    f"{stats['median']:,.2f} | {stats['min']:,.2f} | {stats['max']:,.2f} |"
                )

    tables: List[Dict[str, Any]] = []
    category_shares = kpis.get("category_shares", {})
    categorical_shares = kpis.get("categorical_shares") or analysis.get("categorical_distributions") or {}

    if display_dimensions and (multi_metric_breakdowns or categorical_shares):
        has_numeric_dims = any(multi_metric_breakdowns.get(dim) for dim in display_dimensions)
        has_any_rows = has_numeric_dims or any(categorical_shares.get(dim) for dim in display_dimensions)
        if has_any_rows:
            lines.append("")
            lines.append(
                "## 3. Plan-Driven Breakdown by Dimension"
                if has_numeric_dims
                else "## 3. Categorical Frequency Distributions"
            )
            if has_numeric_dims:
                lines.append(
                    "*Percentage definitions: `Records Share (%)` = group record count / total processed records × 100; "
                    "`Share of Total <metric> (%)` = group metric sum / grand total of that metric × 100.*"
                )
        for dim in display_dimensions:
            group_rows = multi_metric_breakdowns.get(dim, [])
            if group_rows:
                dim_metrics = [
                    m for m in (dimension_metrics.get(dim) or display_metrics)
                    if m in group_rows[0].get("metrics", {})
                ]
                dim_primary = _pick_primary_metric_column(work_df, preferred_metrics=dim_metrics) or primary_metric

                share_lookup = {
                    item["group"]: item
                    for item in category_shares.get(dim, [])
                }
                dim_derived_specs = [
                    (d_name, d_info)
                    for d_name, d_info in derived_results.items()
                    if dim in (d_info.get("by_dimension") or {})
                ]
                derived_lookups = {
                    d_name: {
                        r["group"]: r["value"]
                        for r in d_info["by_dimension"][dim]
                    }
                    for d_name, d_info in dim_derived_specs
                }

                headers = ["Group", "Records", "Records Share (%)"]
                aligns = [":---", "---:", "---:"]
                for m in dim_metrics:
                    headers.extend([f"{m} (Sum)", f"{m} (Mean)"])
                    aligns.extend(["---:", "---:"])
                for d_name, _ in dim_derived_specs:
                    headers.append(d_name)
                    aligns.append("---:")
                if share_lookup and dim_primary:
                    headers.append(f"Share of Total {dim_primary} (%)")
                    aligns.append("---:")

                lines.append(f"### By `{dim}`")
                smeta = sort_metadata.get(dim) or {}
                if smeta.get("sort_by"):
                    order_label = "ascending" if smeta.get("sort_order") == "asc" else "descending"
                    lim = smeta.get("limit")
                    tot_g = smeta.get("total_groups")
                    cap = (
                        f"*Sorted by `{smeta['sort_by']}` ({smeta.get('sort_stat', 'sum')}, {order_label})"
                        + (f" — showing top {len(group_rows)} of {tot_g or len(group_rows)} groups*." if lim else ".*")
                    )
                    lines.append(cap)

                lines.append("| " + " | ".join(headers) + " |")
                lines.append("| " + " | ".join(aligns) + " |")

                structured_rows: List[Dict[str, Any]] = []
                for row in group_rows:
                    grp = row["group"]
                    share_item = share_lookup.get(grp) or {}
                    rec_pct = (
                        share_item.get("record_share_percent")
                        if share_item.get("record_share_percent") is not None
                        else (round((row["count"] / row_count) * 100.0, 2) if row_count > 0 else 0.0)
                    )
                    cells = [grp, str(row["count"]), f"{rec_pct:.2f}%"]
                    row_record: Dict[str, Any] = {
                        "group": grp,
                        "count": row["count"],
                        "record_share_percent": rec_pct,
                    }

                    for m in dim_metrics:
                        m_stats = row["metrics"].get(m, {})
                        m_sum = m_stats.get("sum")
                        m_mean = m_stats.get("mean")
                        cells.append(f"{m_sum:,.2f}" if m_sum is not None else "—")
                        cells.append(f"{m_mean:,.2f}" if m_mean is not None else "—")
                        row_record[f"{m}_sum"] = m_sum
                        row_record[f"{m}_mean"] = m_mean

                    for d_name, _ in dim_derived_specs:
                        d_val = derived_lookups[d_name].get(grp)
                        cells.append(f"{d_val:,.2f}" if d_val is not None else "N/A")
                        row_record[d_name] = d_val

                    if share_lookup and dim_primary:
                        metric_pct = share_item.get("metric_share_percent", 0.0)
                        cells.append(f"{metric_pct:.2f}%")
                        row_record["metric_share_percent"] = metric_pct
                        row_record[f"{dim_primary}_total_share_percent"] = metric_pct

                    lines.append("| " + " | ".join(cells) + " |")
                    structured_rows.append(row_record)

                lines.append("")
                tables.append({"dimension": dim, "rows": structured_rows})
            elif categorical_shares.get(dim):
                items = categorical_shares[dim]
                lines.append(f"### By `{dim}`")
                lines.append("| Group | Records | Records Share (%) |")
                lines.append("| :--- | ---: | ---: |")
                for item in items:
                    lines.append(f"| {item['group']} | {item['count']} | {item['share_percent']:.2f}% |")
                lines.append("")
                tables.append({"dimension": dim, "rows": items})

    anomalies = analysis.get("anomalies", [])
    quality_anoms = [a for a in anomalies if a.get("type") != "iqr_outliers"]
    outlier_anoms = [a for a in anomalies if a.get("type") == "iqr_outliers"]

    lines.append("## 4. Data Validation & Anomalies")
    if not has_analysis:
        lines.append("- *No anomaly or IQR outlier check (`csv_analysis`) was requested or executed in the approved plan.*")
    else:
        lines.append("### Data Quality Issues")
    if quality_anoms:
        for anom in quality_anoms:
            atype = anom.get("type")
            affected = anom.get("affected_rows") or []
            id_notes = ", ".join(
                f"`{r['identifier_column']}={r['row_identifier']}` ({r['value']})"
                for r in affected[:5]
            )
            suffix = f" — e.g. {id_notes}" if id_notes else ""
            if atype == "invalid_numeric_values":
                lines.append(
                    f"- **Invalid non-numeric entries** in `{anom['column']}`: {anom['count']} cell(s) "
                    f"could not be parsed and were excluded as NaN{suffix}."
                )
            elif atype == "negative_values":
                lines.append(
                    f"- **Negative values** in `{anom['column']}`: {anom['count']} record(s) below 0{suffix}."
                )
            else:
                lines.append(f"- **{atype}**: {anom}")
    else:
        lines.append("- No invalid numeric strings or negative value errors detected.")

    lines.append("")
    lines.append("### Statistical Observations (IQR Outliers)")
    lines.append(
        "*Note: IQR outliers flag statistically extreme values relative to Q1/Q3 bounds and are not automatically data errors.*"
    )
    for check in analysis.get("iqr_checks", []):
        if check.get("scope") != "requested":
            continue
        if check.get("status") == "no_outliers":
            lines.append(
                f"- **IQR check** for `{check['column']}`: no statistical outliers detected "
                f"(bounds [{check['lower_bound']:,.2f}, {check['upper_bound']:,.2f}])."
            )
        elif check.get("status") == "not_evaluated":
            lines.append(
                f"- **IQR check** for `{check['column']}`: not evaluated "
                f"({check.get('reason', 'insufficient data')})."
            )
    if outlier_anoms:
        for anom in outlier_anoms:
            outlier_list = anom.get("outliers") or []
            id_notes = ", ".join(
                f"`{o['identifier_column']}={o['row_identifier']}` (value: `{o['value']}`)"
                for o in outlier_list[:10]
            )
            detail_str = f" — Affected: {id_notes}" if id_notes else ""
            lines.append(
                f"- **Statistical outliers (IQR)** in `{anom['column']}`: {anom['count']} record(s) "
                f"outside [{anom['lower_bound']:,.2f}, {anom['upper_bound']:,.2f}]{detail_str}."
            )
    elif not any(
        c.get("scope") == "requested" and c.get("status") in ("no_outliers", "not_evaluated")
        for c in analysis.get("iqr_checks", [])
    ):
        lines.append("- No statistical outliers detected in evaluated numeric columns.")

    qualitative = context.get("qualitative_synthesis") or {}
    synthesis_status = context.get("synthesis_status") or ("generated" if qualitative else "deterministic_only")
    recommendations = qualitative.get("recommendations") or [
        "Focus attention on the highest-contributing segments highlighted in the verified breakdown tables.",
        "Review any flagged missing cells, invalid numeric entries, duplicate records/IDs, or statistical outliers before operational decisions.",
    ]
    summary_text = qualitative.get("summary") or (
        f"Processed {row_count} records deterministically across {col_count} columns."
    )

    lines.append("")
    lines.append("## 5. Executive Summary & Recommendations")
    if synthesis_status == "generated":
        lines.append("*AI Qualitative Interpretation (based strictly on the verified deterministic metrics above):*")
    elif synthesis_status == "deterministic_fallback" and context.get("synthesis_reason"):
        lines.append(f"*Deterministic Executive Summary (Fallback active — {context['synthesis_reason']})*")
    else:
        lines.append("*Deterministic Executive Summary (AI qualitative synthesis skipped or unavailable):*")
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
