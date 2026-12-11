"""Consistent API response envelope.

Every endpoint returns one of:
    {"status": "ok",              "message": ..., "data": ..., "error": null}
    {"status": "demo",            ...}  # clearly labelled demonstration content
    {"status": "not_implemented", ...}  # engine pending in a later stage
    {"status": "error",           ...}  # {"error": {"code": ..., "message": ...}}

The envelope is uniform so the frontend can unwrap results without
special-casing individual endpoints.
"""
from __future__ import annotations

from typing import Any, Optional


def ok(data: Any = None, message: Optional[str] = None) -> dict:
    return {"status": "ok", "message": message, "data": data, "error": None}


def demo(data: Any = None, message: Optional[str] = None) -> dict:
    return {
        "status": "demo",
        "message": message or "Demonstration content — not a real financial result.",
        "data": data,
        "error": None,
    }


def not_implemented(module: str, message: Optional[str] = None) -> dict:
    return {
        "status": "not_implemented",
        "message": message
        or f"The {module} engine is not implemented yet (Stage B). "
        f"It will be wired in a later stage.",
        "data": None,
        "error": None,
    }


def error(message: str, code: str = "INTERNAL_ERROR") -> dict:
    return {"status": "error", "message": message, "data": None, "error": {"code": code, "message": message}}
