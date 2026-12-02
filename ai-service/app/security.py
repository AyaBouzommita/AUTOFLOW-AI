import hashlib
import json
from pathlib import Path
from typing import List
from app.schemas import ApprovedPlanPayload, TaskItem


DANGEROUS_MAGIC_SIGNATURES = [
    b"MZ",              # Windows DOS/PE executable
    b"\x7fELF",         # Linux ELF executable
    b"%PDF",            # PDF document
    b"PK\x03\x04",      # ZIP / Office XML / JAR
    b"\x1f\x8b",        # Gzip archive
]


class SecurityValidationError(Exception):
    """Raised when plan approval, hash verification, or file confinement fails."""

    def __init__(self, message: str, status_code: int = 403):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


_OPTIONAL_PARAM_EXT_KEYS = {
    "group_combinations",
    "sort_by",
    "sort_stat",
    "sort_order",
    "limit",
    "filters",
}


def _canonicalize_value(val):
    if isinstance(val, dict):
        return {k: _canonicalize_value(val[k]) for k in sorted(val.keys())}
    if isinstance(val, list):
        return [_canonicalize_value(v) for v in val]
    return val


def _canonicalize_task_parameters(params_dict: dict) -> dict:
    cleaned = {
        k: v
        for k, v in params_dict.items()
        if not (k in _OPTIONAL_PARAM_EXT_KEYS and v is None)
    }
    return _canonicalize_value(cleaned)


def compute_plan_hash(tasks: List[TaskItem]) -> str:
    """
    Compute deterministic SHA-256 hex digest identical to backend Workflow.computePlanHash.
    """
    if not tasks:
        raise ValueError("Tasks list must be non-empty to compute plan hash")

    canonical_tasks = []
    for t in tasks:
        entry = {
            "id": str(t.id).strip(),
            "name": str(t.name).strip(),
            "tool": str(t.tool).strip(),
            "dependencies": sorted(t.dependencies) if t.dependencies else [],
            "expected_output": str(t.expected_output).strip(),
        }
        if getattr(t, "parameters", None) is not None:
            params_dict = (
                t.parameters.model_dump()
                if hasattr(t.parameters, "model_dump")
                else dict(t.parameters)
            )
            entry["parameters"] = _canonicalize_task_parameters(params_dict)
        canonical_tasks.append(entry)

    serialized = json.dumps(canonical_tasks, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def verify_approved_plan(approved_plan: ApprovedPlanPayload) -> str:
    """
    Independently verify that the submitted approved_plan carries a valid SHA-256 hash
    matching its canonicalized tasks before allowing Agent 2 execution.
    """
    if approved_plan is None:
        raise SecurityValidationError(
            "Execution denied: explicit human approval is required.", status_code=403
        )

    if approved_plan.version < 1:
        raise SecurityValidationError(
            "Execution denied: invalid approved plan version.", status_code=400
        )

    if not approved_plan.tasks:
        raise SecurityValidationError(
            "Execution denied: approved plan contains no tasks.", status_code=400
        )

    expected_hash = compute_plan_hash(approved_plan.tasks)
    submitted_hash = approved_plan.hash.lower().strip()

    if expected_hash != submitted_hash:
        raise SecurityValidationError(
            "Execution denied: approved plan SHA-256 hash mismatch. Plan integrity check failed.",
            status_code=403,
        )

    return expected_hash


def validate_csv_path(
    file_path: str,
    allowed_dirs: List[Path],
    max_size_bytes: int,
) -> Path:
    """
    Verify that the provided CSV path resides strictly inside an authorized directory,
    has a .csv extension, is within size limits, and does not contain binary magic bytes.
    """
    if not file_path or not isinstance(file_path, str):
        raise SecurityValidationError("A valid CSV file path is required.", status_code=400)

    if ".." in Path(file_path).parts:
        raise SecurityValidationError(
            "Security violation: path traversal sequence detected.", status_code=403
        )

    resolved = Path(file_path).resolve()

    is_confined = any(
        resolved == allowed_dir or allowed_dir in resolved.parents
        for allowed_dir in allowed_dirs
    )
    if not is_confined:
        raise SecurityValidationError(
            "Security violation: CSV path outside authorized upload directories.",
            status_code=403,
        )

    if not resolved.exists() or not resolved.is_file():
        raise SecurityValidationError("Dataset CSV file not found on disk.", status_code=404)

    if resolved.suffix.lower() != ".csv":
        raise SecurityValidationError("Only .csv dataset files are permitted.", status_code=400)

    file_size = resolved.stat().st_size
    if file_size == 0:
        raise SecurityValidationError("Uploaded CSV file is completely empty.", status_code=400)

    if file_size > max_size_bytes:
        raise SecurityValidationError(
            f"CSV file exceeds maximum authorized size of {max_size_bytes} bytes.",
            status_code=413,
        )

    with resolved.open("rb") as f:
        header_bytes = f.read(16)

    for sig in DANGEROUS_MAGIC_SIGNATURES:
        if header_bytes.startswith(sig):
            raise SecurityValidationError(
                "Security violation: disguised binary or executable signature detected.",
                status_code=400,
            )

    return resolved
