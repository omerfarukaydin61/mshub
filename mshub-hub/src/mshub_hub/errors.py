"""Hub errors — mshub-docs/03-contracts.md §4.

The API returns them as `{"code", "error", "hint"}`; for jobs the same object is written to the
`error` field.
"""

from __future__ import annotations

# Admission errors (CLI exit code 4): could not start because of the user's environment.
ADMISSION_CODES = {"weights_missing", "vram_busy", "mount_missing"}


class HubError(Exception):
    def __init__(self, code: str, message: str, hint: str = "", status: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.status = status

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "error": self.message, "hint": self.hint}


def not_found(name: str) -> HubError:
    return HubError("not_found", f"no entry named '{name}'", "mshub ls", status=404)
