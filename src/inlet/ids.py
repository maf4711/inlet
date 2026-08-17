from __future__ import annotations

from uuid import UUID, uuid5

INLET_NAMESPACE = UUID("6b1e0d7a-4c91-4f3e-9b2a-1f8c0a7e5d33")


def stable_uuid(*parts: str) -> str:
    key = ":".join(part.strip() or "-" for part in parts)
    return str(uuid5(INLET_NAMESPACE, key))


def slug(value: str, fallback: str = "untitled") -> str:
    cleaned = []
    for char in value.strip().lower():
        if char.isalnum():
            cleaned.append(char)
        elif cleaned and cleaned[-1] != "-":
            cleaned.append("-")
    text = "".join(cleaned).strip("-")
    return (text or fallback)[:80]
