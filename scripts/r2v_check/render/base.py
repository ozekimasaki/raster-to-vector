"""Renderer adapter contract.

An adapter answers two questions before it is allowed to draw anything:
is the backend present, and which measured capabilities does it have?
Unverified backends advertise their expected capabilities but stay disabled
(``verified=False``), so selecting them can only produce an indeterminate
verdict, never a certificate.
"""
from __future__ import annotations

from dataclasses import dataclass


class RendererNotEnabled(RuntimeError):
    """The backend is known but not verified or not connected on this host."""


@dataclass(frozen=True)
class Capabilities:
    backgrounds: tuple[str, ...]
    routes: tuple[str, ...]
    scale: bool
    phase: bool
    plus_lighter: bool

    def as_dict(self) -> dict:
        return {
            'backgrounds': list(self.backgrounds),
            'routes': list(self.routes),
            'scale': self.scale,
            'phase': self.phase,
            'plus_lighter': self.plus_lighter,
        }


@dataclass(frozen=True)
class Probe:
    name: str
    available: bool
    verified: bool
    version: str | None
    reason: str | None
    capabilities: Capabilities

    def as_dict(self) -> dict:
        return {
            'name': self.name,
            'available': self.available,
            'verified': self.verified,
            'version': self.version,
            'reason': self.reason,
            'capabilities': self.capabilities.as_dict(),
        }
