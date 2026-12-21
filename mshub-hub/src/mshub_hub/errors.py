"""Hub hataları — mshub-docs/03-sozlesmeler.md §4.

API'de `{"code", "error", "hint"}` olarak döner; işlerde `error` alanına aynı nesne yazılır.
"""

from __future__ import annotations

# Kabul hataları (CLI çıkış kodu 4): kullanıcının ortamı yüzünden başlatılamadı.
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
    return HubError("not_found", f"'{name}' adında öğe yok", "mshub ls", status=404)
