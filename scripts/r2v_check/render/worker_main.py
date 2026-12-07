"""Worker entry point used by ``r2v_lib.render.render``.

Runs in a subprocess so a crashing browser or renderer cannot take down
the caller. Argument names and exit codes match the legacy
``r2v.py _render-worker`` command.
"""
from __future__ import annotations

import argparse
import json
import sys

from r2v_lib.render import render_worker

_BACKGROUNDS = ('transparent', 'white', 'black', 'color')


def _emit(value: dict) -> None:
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    print(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='r2v_check.render.worker_main')
    parser.add_argument('svg')
    parser.add_argument('--out', required=True)
    parser.add_argument('--renderer', choices=('chromium', 'cairosvg', 'resvg'), required=True)
    parser.add_argument('--scale', type=float, default=1.)
    parser.add_argument('--phase', type=float, nargs=2, default=(0., 0.))
    parser.add_argument('--background', choices=_BACKGROUNDS, default='transparent')
    parser.add_argument('--route', choices=('inline', 'img'), default='inline')
    args = parser.parse_args(argv)
    try:
        result = render_worker(args.svg, args.out, args.renderer, args.scale,
                               tuple(args.phase), args.background, args.route)
    except (ValueError, OSError) as exc:
        _emit({'status': 'failed', 'error': str(exc), 'error_type': type(exc).__name__})
        return 2
    except Exception as exc:
        _emit({'status': 'indeterminate', 'error': str(exc), 'error_type': type(exc).__name__})
        return 3
    _emit(result)
    return 0


if __name__ == '__main__':
    sys.exit(main())
