"""Concrete renderer adapters.

Chromium and CairoSVG delegate to the single moved worker in
``r2v_lib.render`` so pixels and metadata stay byte-identical with the
legacy CLI. resvg is a stub: probing reports presence, but rendering is
refused until its capabilities are measured on the host.
"""
from __future__ import annotations

import shutil
import sys

from ..proc import run_bounded
from .base import Capabilities, Probe, RendererNotEnabled

_BACKGROUNDS = ('transparent', 'white', 'black', 'color')


def _run_python(source: str, timeout: float) -> tuple[bool, str | None, str | None]:
    try:
        run = run_bounded([sys.executable, '-c', source], timeout=timeout)
    except Exception as exc:  # timeout or spawn failure
        return False, None, f'{type(exc).__name__}: {exc}'
    if run.returncode != 0:
        message = (run.stderr or run.stdout or '').strip().splitlines()
        return False, None, message[-1] if message else f'exit {run.returncode}'
    version = (run.stdout or '').strip().splitlines()
    return True, version[-1] if version else None, None


_CHROMIUM_PROBE = (
    'from playwright.sync_api import sync_playwright\n'
    'import os\n'
    'p = sync_playwright().start()\n'
    'b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None, '
    'chromium_sandbox=True)\n'
    'print(b.version)\n'
    'b.close()\n'
    'p.stop()\n'
)

_CAIROSVG_PROBE = 'import cairosvg\nprint(cairosvg.__version__)\n'


class ChromiumAdapter:
    name = 'chromium'
    capabilities = Capabilities(
        backgrounds=_BACKGROUNDS,
        routes=('inline', 'img'),
        scale=True,
        phase=True,
        plus_lighter=True,
    )

    def probe(self) -> Probe:
        ok, version, reason = _run_python(_CHROMIUM_PROBE, 30)
        return Probe(self.name, ok, ok, version if ok else None, reason,
                     self.capabilities)

    def render(self, svg, out, *, scale=1., phase=(0., 0.),
               background='transparent', route='inline'):
        from r2v_lib.render import render
        return render(svg, out, self.name, scale, phase, background, route)


class CairoSVGAdapter:
    name = 'cairosvg'
    capabilities = Capabilities(
        backgrounds=_BACKGROUNDS,
        routes=('inline',),
        scale=True,
        phase=True,
        plus_lighter=False,
    )

    def probe(self) -> Probe:
        ok, version, reason = _run_python(_CAIROSVG_PROBE, 30)
        return Probe(self.name, ok, ok, version if ok else None, reason,
                     self.capabilities)

    def render(self, svg, out, *, scale=1., phase=(0., 0.),
               background='transparent', route='inline'):
        from r2v_lib.render import render
        return render(svg, out, self.name, scale, phase, background, route)


class ResvgAdapter:
    """Stub adapter. Presence is probeable; rendering stays disabled."""

    name = 'resvg'
    capabilities = Capabilities(
        backgrounds=_BACKGROUNDS,
        routes=('inline',),
        scale=True,
        phase=True,
        plus_lighter=False,
    )
    _STUB = ('adapter stub: capabilities not measured on this host; '
             'rendering disabled until verified')

    def probe(self) -> Probe:
        executable = shutil.which('resvg')
        if not executable:
            return Probe(self.name, False, False, None,
                         'resvg binary not found; adapter is a stub (unverified)',
                         self.capabilities)
        try:
            run = run_bounded([executable, '-V'], timeout=10)
        except Exception as exc:
            return Probe(self.name, True, False, None,
                         f'{self._STUB} (version probe failed: {exc})',
                         self.capabilities)
        if run.returncode != 0:
            return Probe(self.name, True, False, None,
                         f'{self._STUB} (version probe exit {run.returncode})',
                         self.capabilities)
        text = (run.stdout or '').strip()
        return Probe(self.name, True, False, text or None, self._STUB,
                     self.capabilities)

    def render(self, svg, out, *, scale=1., phase=(0., 0.),
               background='transparent', route='inline'):
        raise RendererNotEnabled(self._STUB)


_ADAPTERS = {adapter.name: adapter for adapter in
             (ChromiumAdapter(), CairoSVGAdapter(), ResvgAdapter())}
ORDER = ('chromium', 'cairosvg', 'resvg')


def get_adapter(name: str):
    try:
        return _ADAPTERS[name]
    except KeyError:
        raise ValueError(f'Unknown renderer: {name}') from None


def probe_all() -> list[Probe]:
    return [_ADAPTERS[name].probe() for name in ORDER]
