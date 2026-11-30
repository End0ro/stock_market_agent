from dataclasses import asdict, dataclass, field
from typing import Any

STATUSES = ("ok", "none_found", "unavailable")


@dataclass
class Result:
    status: str
    data: Any = None
    reason: str | None = None
    sources: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"invalid status: {self.status!r}")
        if self.status == "unavailable" and not self.reason:
            raise ValueError("unavailable needs a non-empty reason")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def ok(cls, data, sources=None, notes=None) -> "Result":
        return cls("ok", data=data, sources=list(sources or []), notes=list(notes or []))

    @classmethod
    def none_found(cls, notes=None) -> "Result":
        return cls("none_found", notes=list(notes or []))

    @classmethod
    def unavailable(cls, reason: str) -> "Result":
        return cls("unavailable", reason=reason)
