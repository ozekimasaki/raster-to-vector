"""Tests for the standalone r2v-check CLI, report, and renderer adapters."""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from PIL import Image  # noqa: E402

from r2v_check import cli  # noqa: E402
from r2v_check.api import run_check, verify, write_report  # noqa: E402
from r2v_check.images import digest  # noqa: E402
from r2v_check.render import get_adapter  # noqa: E402
from r2v_check.render.base import Capabilities, Probe  # noqa: E402


def make_pair(directory: Path, size: int = 16, color: str = '#336699',
              svg_size: int | None = None):
    raster = directory / 'input.png'
    image = Image.new('RGBA', (size, size), color)
    image.putpixel((0, 0), (0, 0, 0, 255))
    image.save(raster)
    canvas = svg_size or size
    svg = directory / 'result.svg'
    svg.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas}" height="{canvas}" '
        f'viewBox="0 0 {canvas} {canvas}"><rect width="{size}" height="{size}" '
        f'fill="{color}"/></svg>', encoding='utf-8')
    return svg, raster


def fake_render(target: Path):
    def render(svg, out, renderer='auto', scale=1., phase=(0., 0.),
               background='transparent', route='inline'):
        out = Path(out); out.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, out / 'render.png')
        meta = {'status': 'passed', 'renderer': 'fake', 'version': '0.0',
                'failed_attempts': []}
        (out / 'render.json').write_text(json.dumps(meta), encoding='utf-8')
        return meta
    return render


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_threshold_is_indeterminate(self):
        svg, raster = make_pair(self.dir)
        with mock.patch('r2v_lib.render.render', side_effect=fake_render(raster)):
            report, code = verify(svg, raster, artifacts=self.dir / 'a')
        self.assertEqual((report['verdict'], code), ('indeterminate', 2))
        self.assertTrue(any(r.startswith('no_threshold_contract')
                            for r in report['reasons']))
        self.assertEqual(report['exit_code'], code)
        self.assertIsNone(report['thresholds'])
        self.assertTrue((self.dir / 'a' / 'preview.png').is_file())
        self.assertTrue((self.dir / 'a' / 'comparison.png').is_file())
        for name in ('white', 'black', 'color'):
            self.assertTrue((self.dir / 'a' / 'comparison' /
                             f'comparison-{name}.png').is_file())

    def test_threshold_pass_and_fail(self):
        svg, raster = make_pair(self.dir)
        wrong = self.dir / 'wrong.png'
        image = Image.open(raster).copy()
        image.putpixel((1, 0), (255, 0, 0, 255))
        image.save(wrong)
        with mock.patch('r2v_lib.render.render', side_effect=fake_render(raster)):
            passed, code = verify(svg, raster, artifacts=self.dir / 'p',
                                  thresholds={'premultiplied_rgb_mae': 0.01})
        with mock.patch('r2v_lib.render.render', side_effect=fake_render(wrong)):
            failed, bad = verify(svg, raster, artifacts=self.dir / 'f',
                                 thresholds={'premultiplied_rgb_max': 0.01})
        self.assertEqual((passed['verdict'], code), ('passed', 0))
        self.assertEqual((failed['verdict'], bad), ('failed', 1))
        self.assertTrue(any(r.startswith('threshold_violated')
                            for r in failed['reasons']))

    def test_undefined_iou_is_indeterminate(self):
        svg = self.dir / 'blank.svg'
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="8" '
                       'height="8" viewBox="0 0 8 8"></svg>', encoding='utf-8')
        raster = self.dir / 'blank.png'
        Image.new('RGBA', (8, 8), (0, 0, 0, 0)).save(raster)
        with mock.patch('r2v_lib.render.render', side_effect=fake_render(raster)):
            report, code = verify(svg, raster, artifacts=self.dir / 'a',
                                  thresholds={'silhouette_iou': 0.5})
        self.assertEqual((report['verdict'], code), ('indeterminate', 2))
        self.assertIsNone(report['metrics']['silhouette_iou'])
        self.assertTrue(any('unavailable' in r for r in report['reasons']))

    def test_dimension_mismatch(self):
        svg, raster = make_pair(self.dir, size=8, svg_size=16)
        with mock.patch('r2v_lib.render.render',
                        side_effect=AssertionError('must not render')):
            report, code = verify(svg, raster, artifacts=self.dir / 'a')
        self.assertEqual(code, 2)
        self.assertTrue(any(r.startswith('canvas_mismatch')
                            for r in report['reasons']))

    def test_svg_rejected(self):
        svg = self.dir / 'bad.svg'
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="8" '
                       'height="8"><script>alert(1)</script></svg>',
                       encoding='utf-8')
        raster = self.dir / 'input.png'
        Image.new('RGBA', (8, 8), (255, 255, 255, 255)).save(raster)
        report, code = verify(svg, raster, artifacts=self.dir / 'a')
        self.assertEqual((report['verdict'], code), ('failed', 1))
        self.assertTrue(any(r.startswith('svg_rejected')
                            for r in report['reasons']))

    def test_raster_unreadable(self):
        svg, _ = make_pair(self.dir)
        broken = self.dir / 'broken.png'
        broken.write_bytes(b'not an image')
        report, code = verify(svg, broken, artifacts=self.dir / 'a')
        self.assertEqual(code, 2)
        self.assertTrue(any(r.startswith('raster_unreadable')
                            for r in report['reasons']))

    def test_resvg_is_unverified_and_never_renders(self):
        svg, raster = make_pair(self.dir)
        with mock.patch('r2v_lib.render.render',
                        side_effect=AssertionError('must not render')):
            report, code = verify(svg, raster, artifacts=self.dir / 'a',
                                  renderer='resvg')
        self.assertEqual((report['verdict'], code), ('indeterminate', 2))
        self.assertFalse(report['renderer']['verified'])
        self.assertIn('plus_lighter', report['renderer']['capabilities'])
        self.assertFalse(report['renderer']['capabilities']['plus_lighter'])

    def test_input_hashes_track_files(self):
        svg, raster = make_pair(self.dir)
        with mock.patch('r2v_lib.render.render', side_effect=fake_render(raster)):
            first, _ = verify(svg, raster, artifacts=self.dir / '1')
            Image.new('RGBA', (16, 16), '#884422').save(raster)
            second, _ = verify(svg, raster, artifacts=self.dir / '2')
        self.assertNotEqual(first['inputs']['raster']['sha256'],
                            second['inputs']['raster']['sha256'])
        self.assertEqual(first['inputs']['svg']['sha256'],
                         second['inputs']['svg']['sha256'])
        self.assertEqual(first['inputs']['svg']['sha256'], digest(svg))

    def test_report_schema_and_json_roundtrip(self):
        svg, raster = make_pair(self.dir)
        target = self.dir / 'report.json'
        with mock.patch('r2v_lib.render.render', side_effect=fake_render(raster)):
            report, code = verify(svg, raster, artifacts=self.dir / 'a',
                                  thresholds={'premultiplied_rgb_mae': 1.0})
        write_report(target, report)
        loaded = json.loads(target.read_text(encoding='utf-8'))
        self.assertEqual(loaded['schema'], 'r2v-check.report/1')
        self.assertEqual(loaded['tool']['name'], 'r2v-check')
        self.assertEqual(loaded['exit_code'], code)
        self.assertIn(loaded['verdict'], {'passed', 'failed', 'indeterminate'})
        for key in ('premultiplied_rgb_mae', 'premultiplied_rgb_rmse',
                    'premultiplied_rgb_max', 'alpha_max_deficit',
                    'alpha_max_excess', 'silhouette_iou'):
            self.assertIn(key, loaded['metrics'])
        self.assertEqual(len(loaded['worst_crop']['box']), 4)
        self.assertEqual(set(loaded['backgrounds']),
                         {'transparent', 'white', 'black', 'color'})
        self.assertTrue(all(isinstance(r, str) for r in loaded['reasons']))


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_usage_error_exits_64(self):
        with self.assertRaises(SystemExit) as caught:
            cli.main([str(self.dir / 'x.svg')])
        self.assertEqual(caught.exception.code, 64)

    def test_no_threshold_cli_exit_2(self):
        svg, raster = make_pair(self.dir)
        report = self.dir / 'report.json'
        with mock.patch('r2v_lib.render.render', side_effect=fake_render(raster)):
            code = cli.main([str(svg), '--against', str(raster),
                             '--report', str(report), '--quiet'])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(report.read_text())['verdict'],
                         'indeterminate')

    def test_cli_pass_and_fail(self):
        svg, raster = make_pair(self.dir)
        wrong = self.dir / 'wrong.png'
        image = Image.open(raster).copy()
        image.putpixel((1, 0), (255, 0, 0, 255))
        image.save(wrong)
        with mock.patch('r2v_lib.render.render', side_effect=fake_render(raster)):
            good = cli.main([str(svg), '--against', str(raster),
                             '--report', str(self.dir / 'good.json'),
                             '--quiet', '--max-mae', '0.01'])
        with mock.patch('r2v_lib.render.render', side_effect=fake_render(wrong)):
            bad = cli.main([str(svg), '--against', str(raster),
                            '--report', str(self.dir / 'bad.json'),
                            '--quiet', '--max-diff', '0.01'])
        self.assertEqual((good, bad), (0, 1))

    def test_renderers_reports_verified_flags(self):
        caps = Capabilities(('transparent', 'white', 'black', 'color'),
                            ('inline',), True, True, False)
        probes = [Probe('chromium', True, True, '1', None, caps),
                  Probe('resvg', False, False, None, 'stub', caps)]
        out = io.StringIO()
        with mock.patch('r2v_check.render.probe_all', return_value=probes), \
                contextlib.redirect_stdout(out):
            code = cli.main(['renderers'])
        payload = json.loads(out.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual([p['name'] for p in payload['renderers']],
                         ['chromium', 'resvg'])
        self.assertFalse(payload['renderers'][1]['verified'])
        self.assertIn('stub', payload['renderers'][1]['reason'])

    def test_worker_main_is_importable(self):
        env = {**os.environ, 'PYTHONPATH': str(ROOT / 'scripts')}
        run = subprocess.run([sys.executable, '-m', 'r2v_check.render.worker_main',
                              '--help'], capture_output=True, text=True, env=env,
                             cwd=str(self.dir))
        self.assertEqual(run.returncode, 0, run.stderr)


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_auto_records_failed_attempts(self):
        svg, raster = make_pair(self.dir)
        meta = {'status': 'passed', 'renderer': 'cairosvg', 'version': 'x',
                'failed_attempts': []}
        calls = []

        def fake_run(command, *, timeout, cwd=None, env=None):
            calls.append(command)
            if len(calls) == 1:
                return subprocess.CompletedProcess(command, 1, stdout='boom', stderr='')
            out = Path(command[command.index('--out') + 1])
            shutil.copy2(raster, out / 'render.png')
            return subprocess.CompletedProcess(command, 0,
                                               stdout=json.dumps(meta), stderr='')

        with mock.patch('r2v_lib.render.run_bounded', side_effect=fake_run):
            report, code = verify(svg, raster, artifacts=self.dir / 'a')
        self.assertEqual(code, 2)
        self.assertEqual(report['renderer']['name'], 'cairosvg')
        self.assertEqual([item['renderer']
                          for item in report['renderer']['failed_attempts']],
                         ['chromium'])

    def test_explicit_renderer_does_not_fall_back(self):
        svg, raster = make_pair(self.dir)
        calls = []

        def fake_run(command, *, timeout, cwd=None, env=None):
            calls.append(command)
            return subprocess.CompletedProcess(command, 1, stdout='nope', stderr='')

        with mock.patch('r2v_lib.render.run_bounded', side_effect=fake_run):
            report, code = verify(svg, raster, artifacts=self.dir / 'a',
                                  renderer='cairosvg')
        self.assertEqual(code, 2)
        self.assertEqual([item['renderer'] for item in report['render']['attempts']],
                         ['cairosvg'])
        self.assertEqual(len(calls), 1)


class AtomicWriteTests(unittest.TestCase):
    def test_write_is_atomic_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'nested' / 'report.json'
            write_report(target, {'ok': True})
            self.assertTrue(target.is_file())
            self.assertFalse((target.parent / 'report.json.tmp').exists())
            self.assertEqual(json.loads(target.read_text()), {'ok': True})

    def test_failed_replace_removes_temp(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'report.json'
            target.mkdir()
            with self.assertRaises(OSError):
                write_report(target, {'ok': True})
            self.assertFalse((Path(td) / 'report.json.tmp').exists())


class RealRendererEquality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.verified = {}
        for name in ('chromium', 'cairosvg'):
            try:
                cls.verified[name] = get_adapter(name).probe().verified
            except Exception:
                cls.verified[name] = False

    def test_legacy_and_standalone_metrics_are_identical(self):
        tested = 0
        for name, ok in self.verified.items():
            if not ok:
                continue
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                svg, raster = make_pair(root, size=32, color='#2469c8')
                legacy_dir = root / 'legacy'
                standalone_dir = root / 'standalone'
                legacy, legacy_code = run_check(svg, raster, legacy_dir, renderer=name)
                if legacy_code != 0:
                    continue
                standalone, code = verify(
                    svg, raster, artifacts=standalone_dir, renderer=name,
                    thresholds={'premultiplied_rgb_max': 1.0})
                self.assertEqual(code, 0, standalone['reasons'])
                self.assertEqual(legacy['comparison']['metrics'],
                                 standalone['metrics'])
                self.assertEqual(digest(legacy_dir / 'render' / 'render.png'),
                                 digest(standalone_dir / 'render' / 'render.png'))
                tested += 1
        if not tested:
            self.skipTest('no verified renderer on this host')


if __name__ == '__main__':
    unittest.main(verbosity=2)
