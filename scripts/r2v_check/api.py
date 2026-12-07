"""Orchestration shared by the legacy ``r2v.py check`` and ``r2v-check``.

``run_check`` returns the legacy report dict and legacy exit code without
printing, so ``r2v.py`` keeps its exact stdout shape. ``verify`` builds the
standalone report and applies explicit thresholds only.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .images import compare, load_image, save_json
from .render import get_adapter
from .svg import inspect

SCHEMA = 'r2v-check.report/1'

_THRESHOLD_KIND = {
    'premultiplied_rgb_mae': 'max',
    'premultiplied_rgb_rmse': 'max',
    'premultiplied_rgb_max': 'max',
    'alpha_max_deficit': 'max',
    'alpha_max_excess': 'max',
    'silhouette_iou': 'min',
}


def write_report(path, value) -> Path:
    """Write JSON atomically: temp file in the same directory, then replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    try:
        text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
        tmp.write_text(text + '\n', encoding='utf-8')
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
    return path


def run_check(svg, source, out, frame=None, renderer='auto'):
    """Legacy check body. Returns ``(report, exit_code)``; no printing."""
    from r2v_lib.render import render
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    info, root = inspect(svg)
    result = {'overall': 'indeterminate', 'svg': info, 'visual_review': 'indeterminate',
              'topology': 'indeterminate', 'geometry_certificate': 'indeterminate',
              'stopping_reason': 'measurement_complete_no_fidelity_threshold', 'revision_history': []}
    if root is None:
        result['overall'] = 'failed'; result['stopping_reason'] = 'SVG_rejected'
        save_json(out/'report.json', result); return result, 2
    try:
        im, meta = load_image(source, frame); result['source'] = meta
        if abs(im.width-info['width']) > 1e-6 or abs(im.height-info['height']) > 1e-6:
            raise ValueError('SVG canvas must match normalized source dimensions; no implicit resizing')
        result['render'] = render(svg, out/'render', renderer)
        result['comparison'] = compare(source, out/'render/render.png', out/'comparison', frame)
        shutil.copy2(out/'render/render.png', out/'preview.png')
        shutil.copy2(out/'comparison/comparison.png', out/'comparison.png')
    except Exception as exc:
        result['stopping_reason'] = 'validation_incomplete'; result['error'] = str(exc)
        save_json(out/'report.json', result)
        return result, 2 if isinstance(exc, (ValueError, OSError)) else 3
    save_json(out/'report.json', result)
    return result, 0


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return None


def verify(svg, against, *, artifacts, renderer='auto', frame=None,
           thresholds=None):
    """Measure one SVG against one raster. Returns ``(report, exit_code)``.

    Exit codes: 0 passed, 1 failed, 2 indeterminate. ``thresholds`` maps
    canonical metric names to limits; ``None`` or empty never decides.
    """
    svg = Path(svg)
    against = Path(against)
    artifacts = Path(artifacts)
    artifacts.mkdir(parents=True, exist_ok=True)
    report = {
        'schema': SCHEMA,
        'tool': {'name': 'r2v-check', 'version': _version()},
        'verdict': 'indeterminate',
        'exit_code': 2,
        'reasons': [],
        'thresholds': dict(thresholds) if thresholds else None,
        'inputs': {'svg': {'path': str(svg)}, 'raster': {'path': str(against)}},
        'svg': None,
        'renderer': None,
        'render': None,
        'comparison': None,
        'metrics': None,
        'backgrounds': None,
        'worst_crop': None,
        'artifacts': None,
        'notes': [],
    }

    info, root = inspect(svg)
    report['svg'] = info
    report['inputs']['svg'].update({
        'bytes': info.get('bytes'),
        'sha256': info.get('svg_sha256'),
    })
    if root is None:
        report['verdict'] = 'failed'
        report['exit_code'] = 1
        report['reasons'].append('svg_rejected: the structure check rejected this SVG')
        return report, 1

    try:
        image, raster_meta = load_image(against, frame)
    except Exception as exc:
        report['inputs']['raster'].update({'error': f'{type(exc).__name__}: {exc}'})
        report['reasons'].append('raster_unreadable: the reference raster could not be decoded')
        return report, 2
    report['inputs']['raster'].update(raster_meta)

    if abs(image.width - info['width']) > 1e-6 or abs(image.height - info['height']) > 1e-6:
        report['reasons'].append(
            f'canvas_mismatch: raster {image.width}x{image.height} != SVG '
            f'{info["width"]}x{info["height"]}; no implicit resizing')
        return report, 2

    render_dir = artifacts / 'render'
    comparison_dir = artifacts / 'comparison'

    probe = None
    if renderer == 'resvg':
        probe = get_adapter('resvg').probe()
        report['renderer'] = probe.as_dict()
        if not probe.verified:
            code = 'renderer_unavailable' if not probe.available else 'renderer_unverified'
            report['reasons'].append(
                f'{code}: {probe.reason or "resvg self-test did not pass"}')
            return report, 2
        if info.get('plus_lighter') and not probe.capabilities.plus_lighter:
            report['reasons'].append(
                'renderer_unsupported: this resvg build did not reproduce '
                'plus-lighter in the self-test')
            return report, 2

    try:
        from r2v_lib.render import render
        meta = render(svg, render_dir, renderer, 1., (0., 0.), 'transparent', 'inline')
    except Exception as exc:
        failed = _read_json(render_dir / 'render.json')
        if failed is not None:
            report['render'] = failed
        report['reasons'].append(f'render_failed: {type(exc).__name__}: {exc}')
        return report, 2

    report['render'] = meta
    report['renderer'] = {
        'name': meta.get('renderer'),
        'version': meta.get('version'),
        'failed_attempts': meta.get('failed_attempts', []),
    }
    if probe is not None:
        report['renderer']['capabilities'] = probe.capabilities.as_dict()

    try:
        comparison = compare(against, render_dir / 'render.png', comparison_dir, frame)
    except Exception as exc:
        report['reasons'].append(f'comparison_failed: {type(exc).__name__}: {exc}')
        return report, 2

    shutil.copy2(render_dir / 'render.png', artifacts / 'preview.png')
    shutil.copy2(comparison_dir / 'comparison.png', artifacts / 'comparison.png')
    metrics = comparison['metrics']
    report['comparison'] = comparison
    report['metrics'] = metrics
    report['notes'].extend(comparison.get('notes', []))
    report['backgrounds'] = {
        'transparent': {'difference': str(comparison_dir / 'difference.png'),
                        'alpha_difference': str(comparison_dir / 'alpha-difference.png')},
        'white': str(comparison_dir / 'comparison-white.png'),
        'black': str(comparison_dir / 'comparison-black.png'),
        'color': str(comparison_dir / 'comparison-color.png'),
    }
    report['worst_crop'] = {'box': comparison['worst_crop_box'],
                            'path': str(comparison_dir / 'worst-crop.png')}
    report['artifacts'] = {
        'directory': str(artifacts),
        'preview': str(artifacts / 'preview.png'),
        'comparison_panel': str(artifacts / 'comparison.png'),
        'render': str(render_dir / 'render.png'),
        'render_meta': str(render_dir / 'render.json'),
        'comparison': str(comparison_dir / 'comparison.json'),
        'backgrounds': str(comparison_dir),
        'worst_crop': str(comparison_dir / 'worst-crop.png'),
    }
    if meta.get('failed_attempts'):
        report['notes'].append(
            'Renderer fallback attempted: ' +
            ', '.join(item.get('renderer', '?') for item in meta['failed_attempts']))

    if not thresholds:
        report['reasons'].append(
            'no_threshold_contract: no pass/fail threshold was supplied, '
            'so the verdict remains indeterminate')
        return report, 2

    unknown = set(thresholds) - set(_THRESHOLD_KIND)
    if unknown:
        raise ValueError(f'Unknown threshold metric(s): {sorted(unknown)}')
    violations = []
    for metric, limit in thresholds.items():
        kind = _THRESHOLD_KIND[metric]
        actual = metrics.get(metric)
        if actual is None:
            report['reasons'].append(
                f'{metric}_unavailable: the metric is undefined for this pair')
            return report, 2
        if kind == 'max' and actual > limit:
            violations.append(f'{metric}: {actual:.9g} > {limit:.9g}')
        elif kind == 'min' and actual < limit:
            violations.append(f'{metric}: {actual:.9g} < {limit:.9g}')
    if 'silhouette_iou' in thresholds and not metrics.get('silhouette_informative', True):
        report['notes'].append(
            'silhouette_iou is not informative for a fully opaque raster; '
            'IoU=1 does not prove shape fidelity')
    if violations:
        report['verdict'] = 'failed'
        report['exit_code'] = 1
        report['reasons'].extend('threshold_violated: ' + item for item in violations)
        return report, 1
    report['verdict'] = 'passed'
    report['exit_code'] = 0
    return report, 0


def _version() -> str:
    from . import __version__
    return __version__
