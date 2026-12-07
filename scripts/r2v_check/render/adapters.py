"""Concrete renderer adapters.

Chromium and CairoSVG delegate to the single moved worker in
``r2v_lib.render`` so pixels and metadata stay byte-identical with the
legacy CLI. resvg is enabled only after a functional self-test on this
host; if the self-test fails, the adapter reports why and stays unverified.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

from ..proc import run_bounded
from .base import Capabilities, Probe

_BACKGROUNDS = ('transparent', 'white', 'black', 'color')

_RESVG_BLEND_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" '
    'viewBox="0 0 64 64">'
    '<rect x="4" y="4" width="40" height="40" fill="#808080" '
    'style="mix-blend-mode:plus-lighter"/>'
    '<rect x="20" y="20" width="40" height="40" fill="#808080" '
    'style="mix-blend-mode:plus-lighter"/>'
    '</svg>'
)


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


def _resvg_selftest(executable: str):
    """Return (renders, plus_lighter, version, reason)."""
    version = None
    try:
        probe = run_bounded([executable, '-V'], timeout=10)
        if probe.returncode != 0:
            return False, False, None, f'version probe exit {probe.returncode}'
        lines = (probe.stdout or '').strip().splitlines()
        version = lines[-1] if lines else None
        with tempfile.TemporaryDirectory() as td:
            svg = Path(td) / 'blend.svg'
            png = Path(td) / 'blend.png'
            svg.write_text(_RESVG_BLEND_SVG, encoding='utf-8')
            run = run_bounded([executable, '--zoom', '1', str(svg), str(png)],
                              timeout=20)
            if run.returncode != 0 or not png.is_file():
                message = (run.stderr or run.stdout or '').strip().splitlines()
                detail = message[-1] if message else f'exit {run.returncode}'
                return False, False, version, f'self-test render failed: {detail}'
            from PIL import Image
            with Image.open(png) as raw:
                image = raw.convert('RGBA')
            if image.size != (64, 64):
                return False, False, version, f'self-test size {image.size} unexpected'
            single = image.getpixel((8, 8))
            overlap = image.getpixel((30, 30))
            corner = image.getpixel((60, 60))
            if single != (128, 128, 128, 255) or corner[3] != 0:
                return False, False, version, 'self-test basic pixel mismatch'
            blend = overlap == (255, 255, 255, 255)
            return True, blend, version, None
    except Exception as exc:
        return False, False, version, f'{type(exc).__name__}: {exc}'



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
    """resvg CLI adapter, verified by a functional self-test on this host."""

    name = 'resvg'
    capabilities = Capabilities(
        backgrounds=_BACKGROUNDS,
        routes=('inline',),
        scale=True,
        phase=True,
        plus_lighter=False,  # replaced by the measured value in probe()
    )

    def _executable(self):
        return os.environ.get('RESVG_PATH') or shutil.which('resvg')

    def probe(self) -> Probe:
        executable = self._executable()
        if not executable:
            return Probe(self.name, False, False, None,
                         'resvg binary not found; install resvg or set RESVG_PATH',
                         self.capabilities)
        renders, plus_lighter, version, reason = _resvg_selftest(executable)
        capabilities = Capabilities(
            backgrounds=self.capabilities.backgrounds,
            routes=self.capabilities.routes,
            scale=self.capabilities.scale,
            phase=self.capabilities.phase,
            plus_lighter=plus_lighter,
        )
        return Probe(self.name, True, renders, version, reason, capabilities)

    def render(self, svg, out, *, scale=1., phase=(0., 0.),
               background='transparent', route='inline'):
        from r2v_lib.render import render
        return render(svg, out, self.name, scale, phase, background, route)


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
