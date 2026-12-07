"""Compatibility shim. Implementation lives in r2v_check.images.

Keeps the old Skill-facing import path working while the standalone
verifier owns the implementation.
"""
from __future__ import annotations

from r2v_check.images import (
    MAX_PIXELS,
    SATURATION_STRATUM_MIN,
    analyze,
    compare,
    digest,
    load_image,
    propose,
    save_json,
)

__all__ = [
    'MAX_PIXELS',
    'SATURATION_STRATUM_MIN',
    'analyze',
    'compare',
    'digest',
    'load_image',
    'propose',
    'save_json',
]
