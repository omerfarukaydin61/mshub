"""CLI errors and exit codes — mshub-docs/03-contracts.md §4 (code table) and §5."""

from __future__ import annotations

from typing import Any

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_UNREACHABLE = 3
EXIT_ADMISSION = 4
EXIT_FAILED = 5
EXIT_INTERRUPTED = 130

# Hub error code → exit code. Codes not in the table are request-time errors: 2.
_EXIT_BY_CODE = {
    "bad_params": EXIT_USAGE,
    "bad_input": EXIT_USAGE,
    "weights_missing": EXIT_ADMISSION,
    "vram_busy": EXIT_ADMISSION,
    "mount_missing": EXIT_ADMISSION,
    "build_failed": EXIT_FAILED,
    "start_timeout": EXIT_FAILED,
    "start_failed": EXIT_FAILED,
    "crashed": EXIT_FAILED,
    "infer_failed": EXIT_FAILED,
    "hub_restarted": EXIT_FAILED,
}

HUB_START_HINT = (
    "Is Docker Desktop running? To start the hub, in the mshub-platform folder: make up"
)


class CliError(Exception):
    def __init__(self, message: str, hint: str = "", exit_code: int = EXIT_USAGE, code: str = ""):
        super().__init__(message)
        self.message = message
        self.hint = hint
        self.exit_code = exit_code
        self.code = code


def exit_code_for(code: str) -> int:
    return _EXIT_BY_CODE.get(code, EXIT_USAGE)


def from_error_object(obj: Any, fallback_exit: int = EXIT_USAGE) -> CliError:
    """The hub's `{"code", "error", "hint"}` object (an HTTP response or a job's `error` field)."""
    if isinstance(obj, dict) and isinstance(obj.get("code"), str):
        code = obj["code"]
        exit_code = _EXIT_BY_CODE.get(code, fallback_exit)
        return CliError(str(obj.get("error", code)), str(obj.get("hint") or ""), exit_code, code)
    if isinstance(obj, dict) and "detail" in obj:  # FastAPI's own validation error
        return CliError(f"the hub rejected the request: {obj['detail']}", "", EXIT_USAGE)
    return CliError(f"hub error: {obj}", "", fallback_exit)
