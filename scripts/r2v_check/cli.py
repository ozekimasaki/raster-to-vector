"""``r2v-check`` command line.

Verdicts are opt-in: without at least one explicit threshold the tool never
returns 0/1. 閾値を渡さない限り合否は判定しない。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from .api import write_report, verify

_THRESHOLDS = (
    ('max_mae', 'max-mae', 'premultiplied_rgb_mae'),
    ('max_rmse', 'max-rmse', 'premultiplied_rgb_rmse'),
    ('max_diff', 'max-diff', 'premultiplied_rgb_max'),
    ('max_alpha_deficit', 'max-alpha-deficit', 'alpha_max_deficit'),
    ('max_alpha_excess', 'max-alpha-excess', 'alpha_max_excess'),
    ('min_iou', 'min-iou', 'silhouette_iou'),
)


class _Parser(argparse.ArgumentParser):
    """Usage errors exit 64 instead of argparse's default 2."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(64, f'{self.prog}: error: {message}\n')


def _unit(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise argparse.ArgumentTypeError('must be a finite number in [0, 1]')
    return value


def _check_parser() -> _Parser:
    parser = _Parser(
        prog='r2v-check',
        description=(
            'Measure one SVG against one reference raster. '
            'Thresholds are opt-in: with no --max-*/--min-iou the verdict is '
            'indeterminate (exit 2). 閾値を渡さない限り合否は判定しない。'
        ),
        epilog=(
            'Exit codes: 0 passed, 1 failed, 2 indeterminate, 64 usage error. '
            'A passed verdict only means every supplied threshold held; it is '
            'not a general quality certificate.'
        ),
    )
    parser.add_argument('svg', help='SVG file to measure')
    parser.add_argument('--against', required=True, metavar='PNG',
                        help='reference raster (PNG, JPEG, or WebP)')
    parser.add_argument('--renderer', choices=('auto', 'chromium', 'cairosvg', 'resvg'),
                        default='auto',
                        help=('auto tries chromium then cairosvg; resvg runs '
                              'only after its self-test passes on this host'))
    parser.add_argument('--report', default='r2v-check.json',
                        help='report path (default: r2v-check.json)')
    parser.add_argument('--artifacts', default=None,
                        help='artifact directory (default: <report stem>.assets)')
    parser.add_argument('--frame', type=int, default=None,
                        help='frame index for multi-frame rasters')
    parser.add_argument('--quiet', action='store_true',
                        help='write the report without printing it')
    for dest, flag, _ in _THRESHOLDS:
        parser.add_argument(f'--{flag}', dest=dest, type=_unit, default=None,
                            metavar='0..1', help=f'threshold for {flag}')
    return parser


def _emit(value) -> None:
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    print(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def _renderers(argv) -> int:
    from .render import probe_all
    parser = _Parser(
        prog='r2v-check renderers',
        description=('Probe each renderer adapter. verified=false means the '
                     'adapter must not be used to certify a measurement.'),
    )
    parser.parse_args(argv)
    _emit({
        'renderers': [probe.as_dict() for probe in probe_all()],
        'note': ('Capabilities are measured per host. A resvg build is usable '
                 'only when its self-test passes and verified is true.'),
    })
    return 0


def _run(argv) -> int:
    args = _check_parser().parse_args(argv)
    thresholds = {metric: getattr(args, dest)
                  for dest, _, metric in _THRESHOLDS
                  if getattr(args, dest) is not None}
    report_path = Path(args.report)
    artifacts = (Path(args.artifacts) if args.artifacts
                 else report_path.parent / (report_path.stem + '.assets'))
    try:
        report, code = verify(args.svg, args.against, artifacts=artifacts,
                              renderer=args.renderer, frame=args.frame,
                              thresholds=thresholds or None)
    except Exception as exc:
        from . import __version__
        report = {
            'schema': 'r2v-check.report/1',
            'tool': {'name': 'r2v-check', 'version': __version__},
            'verdict': 'indeterminate',
            'exit_code': 2,
            'reasons': [f'internal_error: {type(exc).__name__}: {exc}'],
            'thresholds': thresholds or None,
            'inputs': {'svg': {'path': str(args.svg)},
                       'raster': {'path': str(args.against)}},
            'svg': None, 'renderer': None, 'render': None, 'comparison': None,
            'metrics': None, 'backgrounds': None, 'worst_crop': None,
            'artifacts': None, 'notes': [],
        }
        code = 2
    write_report(report_path, report)
    if not args.quiet:
        _emit(report)
    return code


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == 'renderers':
        return _renderers(argv[1:])
    return _run(argv)


if __name__ == '__main__':
    raise SystemExit(main())
