"""Modular Tribunal Constitucional (TC) verification layer for leyes-pe v0.4.0.

Stdlib-only package keeping TC ingestion, canonical IDs, anti-false-positive gate,
Lean codegen, linter check and web rendering cleanly decoupled from existing scripts.
"""

from .ids import (
    ALLOWED_TC_HOSTS,
    canonical_exp_id,
    format_exp_cita,
    is_allowed_host,
    is_leap,
    month_len,
    next_day,
    parse_iso_yyyymmdd,
    valid_date,
)

__all__ = [
    "ALLOWED_TC_HOSTS",
    "canonical_exp_id",
    "format_exp_cita",
    "is_allowed_host",
    "is_leap",
    "month_len",
    "next_day",
    "parse_iso_yyyymmdd",
    "valid_date",
]
