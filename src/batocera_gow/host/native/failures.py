"""Bounded original failure chains and private operation facts."""

import base64
import os
from collections.abc import Mapping

from batocera_gow.common.records import record

MAX_FACT_MAPPING_ITEMS = 64

MAX_ERROR_PATH = 4096

MAX_CAUSES = 8

MAX_SYSTEM_OPERATIONS = 8

MAX_ERROR_NOTES = 8


class _FactBounds:
    """Track one recursive fact budget and only its currently active containers."""

    def __init__(self, *, system_receipts: bool) -> None:
        self.remaining = 2 * 1024**2 if system_receipts else 65536
        self.maximum_depth = 20 if system_receipts else 8
        self.maximum_string = 128 * 1024 if system_receipts else 8192
        self.maximum_items = 128 if system_receipts else 64
        self.truncated = False
        self.active: set[int] = set()

    def visit(self, item: object, depth: int) -> object:
        self.remaining -= 1
        if self.remaining <= 0 or depth >= self.maximum_depth:
            self.truncated = True
            return {"unavailable": "fact-bound"}
        if item is None or isinstance(item, (bool, int, float)):
            return item
        if isinstance(item, str):
            return self.string(item)
        if isinstance(item, bytes):
            return self.binary(item)
        return self.container(item, depth)

    def string(self, item: str) -> object:
        limit = min(self.maximum_string, self.remaining)
        self.remaining -= min(len(item), limit)
        if len(item) > limit:
            self.truncated = True
            return {"value": item[:limit], "truncated": True, "characters": len(item)}
        return item

    def binary(self, item: bytes) -> dict[str, object]:
        limit = min(65536, max(0, self.remaining * 3 // 4))
        encoded = base64.b64encode(item[:limit]).decode("ascii")
        self.remaining -= len(encoded)
        self.truncated = self.truncated or len(item) > limit
        return {
            "encoding": "base64",
            "value": encoded,
            "bytes": len(item),
            "truncated": len(item) > limit,
        }

    def container(self, item: object, depth: int) -> object:
        if id(item) in self.active:
            self.truncated = True
            return {"unavailable": "cyclic-facts"}
        if isinstance(item, Mapping):
            return self.mapping(item, depth + 1)
        if isinstance(item, (list, tuple)):
            self.active.add(id(item))
            try:
                result = [
                    self.visit(child, depth + 1)
                    for child in item[: self.maximum_items]
                    if self.remaining > 0
                ]
                if len(result) != len(item):
                    self.truncated = True
                return result
            finally:
                self.active.remove(id(item))
        self.truncated = True
        return {"unavailable": type(item).__name__}

    def mapping(self, items: Mapping[str, object], depth: int) -> dict[str, object]:
        self.active.add(id(items))
        result: dict[str, object] = {}
        try:
            for ordinal, (key, item) in enumerate(items.items()):
                if ordinal >= MAX_FACT_MAPPING_ITEMS or self.remaining <= 0:
                    self.truncated = True
                    result["_truncated"] = True
                    break
                if not isinstance(key, str):
                    self.truncated = True
                    continue
                name = key[:128]
                self.remaining -= max(1, len(name))
                if name != key:
                    self.truncated = True
                result[name] = self.visit(item, depth)
            return result
        finally:
            self.active.remove(id(items))


def _bounded_facts(
    value: Mapping[str, object],
    *,
    system_receipts: bool = False,
) -> tuple[dict[str, object], bool]:
    """Bound generic operands or the finite system dispatch's original receipts."""
    bounds = _FactBounds(system_receipts=system_receipts)
    result = bounds.mapping(value, 0)
    return result, bounds.truncated


def failure_record(
    operation: str, error: BaseException, operands: Mapping[str, object] | None = None
) -> dict[str, object]:
    """Preserve a bounded cycle-safe private chain, including implicit OS causes."""

    def describe(value: BaseException, maximum: int) -> dict[str, object]:
        message = str(value)
        observed: dict[str, object] = {
            "class": type(value).__name__,
            "message": message[:maximum],
            "message_truncated": len(message) > maximum,
            "errno": value.errno if isinstance(value, OSError) else None,
        }
        actual_operands: dict[str, object] = {}
        if isinstance(value, OSError):
            for name, path in (
                ("filename", value.filename),
                ("filename2", value.filename2),
            ):
                if path is not None:
                    actual_operands[name] = os.fsdecode(path)[:4096]
                    actual_operands[name + "_truncated"] = (
                        len(os.fsdecode(path)) > MAX_ERROR_PATH
                    )
        observed["operands"] = actual_operands
        details = getattr(value, "facts", None)
        if isinstance(details, Mapping):
            original = details.get("original_failure")
            operations = (
                original.get("operations") if isinstance(original, Mapping) else None
            )
            receipts = (
                isinstance(operations, list)
                and len(operations) <= MAX_SYSTEM_OPERATIONS
                and all(isinstance(item, Mapping) for item in operations)
            )
            observed["details"], observed["details_truncated"] = _bounded_facts(
                details, system_receipts=receipts
            )
        notes = getattr(value, "__notes__", ())
        if notes:
            observed["notes"] = [str(note)[:8192] for note in notes[:8]]
            observed["notes_truncated"] = len(notes) > MAX_ERROR_NOTES
        return observed

    result = describe(error, 65536)
    result["operation"] = operation
    observed_operands, clipped = _bounded_facts(operands or {})
    observed_operands.update(record(result["operands"]))
    result.update(operands=observed_operands, operands_truncated=clipped)
    seen = {id(error)}
    chain: list[dict[str, object]] = []
    current = error.__cause__ or (
        error.__context__ if not error.__suppress_context__ else None
    )
    while current is not None and len(chain) < MAX_CAUSES and id(current) not in seen:
        seen.add(id(current))
        chain.append(describe(current, 8192))
        current = current.__cause__ or (
            current.__context__ if not current.__suppress_context__ else None
        )
    result.update(
        causes=chain,
        cause_chain_truncated=current is not None,
        cause_chain_cycle=current is not None and id(current) in seen,
    )
    return result
