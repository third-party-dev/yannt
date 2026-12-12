"""Astro export links follow the receiving site's route conventions."""

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml
from lxml import html

ENGINE = Path(__file__).resolve().parents[1] / 'engine'


@unittest.skipUnless(importlib.util.find_spec('mdit_py_plugins'), 'pipeline Markdown dependencies unavailable')
class AstroRouteTests(unittest.TestCase):
    def test_trailing_slash_modes_with_base(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'first.md').write_text(
                '# First\n\n[Target](second.md#target)\n\n## Details\n\n### Beyond the TOC\n')
            (root / 'second.md').write_text('# Target\n')
            manifest = {'title': 'Test', 'parts': [
                {'id': 'first', 'type': 'md', 'src': 'first.md'},
                {'id': 'second', 'type': 'md', 'src': 'second.md'},
            ]}
            (root / 'manifest.yml').write_text(yaml.safe_dump(manifest))
            (root / 'templates').mkdir()
            templates = ENGINE.parent / 'templates'
            for name in ('PipelineContent.astro', 'pipeline-toc.ts'):
                (root / 'templates' / name).write_text((templates / name).read_text())
            for mode, suffix in [('never', ''), ('always', '/')]:
                with self.subTest(mode=mode):
                    result = subprocess.run([sys.executable, str(ENGINE / 'build.py'),
                                             '--root', str(root), '--targets', 'astro',
                                             '--astro-prefix', 'docs/test', '--astro-base', '/project',
                                             '--astro-trailing-slash', mode], text=True, capture_output=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    pages = root / 'out/astro/src/content/docs/docs/test'
                    fragment = html.parse(pages / '_pipeline/first.html')
                    self.assertIn('/project/docs/test/second' + suffix + '#second--target',
                                  fragment.xpath('//a/@href'))
                    self.assertIn("./_pipeline/index.html?raw", (pages / 'index.mdx').read_text())
                    index = html.parse(pages / '_pipeline/index.html')
                    self.assertEqual(index.xpath('//ul[not(ancestor::ul)]/li/a/@href'),
                                     ['/project/docs/test/first' + suffix, '/project/docs/test/second' + suffix])
                    self.assertEqual(index.xpath('//ul[not(ancestor::ul)]/li[1]/ul/li/a/@href'),
                                     ['/project/docs/test/first' + suffix + '#first--details'])


if __name__ == '__main__':
    unittest.main()
