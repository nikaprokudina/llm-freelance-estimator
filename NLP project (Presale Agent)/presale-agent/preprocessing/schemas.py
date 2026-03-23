from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class Message:
    role: str
    text: str
    ts: str | None = None
    speaker: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("speaker", None)
        return data


@dataclass
class Attachment:
    type: str
    text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Entities:
    budget: str | None = None
    deadline: str | None = None
    stack: list[str] = field(default_factory=list)
    requirements: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PreprocessingResult:
    session_id: str
    messages: list[Message] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)
    entities: Entities = field(default_factory=Entities)
    input_tokens: int = 0
    agent_text: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    def to_contract(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "messages": [m.to_dict() for m in self.messages],
            "attachments": [a.to_dict() for a in self.attachments],
            "entities": self.entities.to_dict(),
            "input_tokens": self.input_tokens,
        }

    def to_session_payload(self) -> dict[str, Any]:
        payload = self.to_contract()
        payload["meta"] = self.meta
        return payload
