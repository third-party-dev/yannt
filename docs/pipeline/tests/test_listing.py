"""Regression checks for source discovery, highlighting, and resolver composition."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lxml import html

GENERATORS = Path(__file__).resolve().parents[1] / 'generators'
sys.path.insert(0, str(GENERATORS))
from source_tree import discover


class ListingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / 'tree'
        self.source.mkdir()
        self.output = self.root / 'listing.html'

    def write(self, name, content):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def generate(self, *options, success=True):
        result = subprocess.run([sys.executable, str(GENERATORS / 'listing.py'), 'tree',
                                 '--root', str(self.root), '--out', str(self.output),
                                 '--symbols', str(self.root / 'symbols.json'), *options],
                                text=True, capture_output=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
            return html.parse(self.output)
        self.assertNotEqual(result.returncode, 0)
        return result.stderr

    def test_ignore_rules_match_git(self):
        if not shutil.which('git'):
            self.skipTest('git is unavailable')
        self.write('.gitignore', '*.tmp\n/root.txt\nbuild/\n!keep.tmp\n')
        self.write('sub/.gitignore', '*.txt\n!keep.txt\n')
        for name in ('drop.tmp', 'keep.tmp', 'root.txt', 'sub/root.txt', 'sub/keep.txt',
                     'build/keep.txt', 'sub/code.py', '.hidden', 'a/deep/remove.log'):
            self.write(name, 'text')
        subprocess.run(['git', 'init', '-q', str(self.source)], check=True)
        discovered = set(discover(self.source, patterns=['.git/'], gitignore=True))
        for path in self.source.rglob('*'):
            if path.is_file() and '.git' not in path.relative_to(self.source).parts:
                ignored = subprocess.run(['git', '-C', str(self.source), 'check-ignore',
                                          '-q', '--no-index', '--', str(path)]).returncode == 0
                self.assertEqual(path not in discovered, ignored, str(path))
        rules = self.root / 'rules'
        rules.write_text('**/*.log\n!a/deep/remove.log\n', encoding='utf-8')
        self.assertIn(self.source / 'a/deep/remove.log', discover(self.source, [rules]))
        self.write('a/deep/other.log', 'excluded')
        self.assertNotIn(self.source / 'a/deep/other.log', discover(self.source, [rules]))

    def test_every_file_and_verbatim_highlighting(self):
        examples = {'code.py': 'def use(value):\n    copy = value\n    copy = copy\n    return copy\n',
                    'code.c': 'int add(int a) { return a + 1; }\n',
                    'file.js': 'const message = "<&>";\n',
                    'config.json': '{"value": 1}\n', 'README.md': '# Example\n',
                    'script': '#!/bin/sh\nprintf "hello"\n', '.hidden': 'secret text\n',
                    'unknown.xyzq': 'unclassified prose\n', 'broken.py': 'def broken(\n',
                    'a-b.txt': 'first\n', 'a_b.txt': 'second\n', 'empty': ''}
        for name, source in examples.items():
            self.write(name, source)
        (self.source / 'binary.dat').write_bytes(b'\x00\xff\x01')
        (self.source / 'link').symlink_to('../outside')
        tree = self.generate()
        sections = tree.xpath('//section[@data-source-file]')
        self.assertEqual(len(sections), len(examples) + 2)
        for section in sections:
            name = section.get('data-source-file')
            if name in examples:
                lines = section.xpath('.//div[@class="l"]/span[@class="c"]')
                rendered = [line.text_content().removesuffix('\u200b') for line in lines]
                expected = examples[name].splitlines() or ['']
                self.assertEqual(rendered, expected, name)
        self.assertEqual(len(tree.xpath('//@id')), len(set(tree.xpath('//@id'))))
        self.assertTrue(tree.xpath('//span[starts-with(@class,"tok-")]'))
        self.assertTrue(tree.xpath('//a[@data-source-download]'))
        self.assertTrue(tree.xpath('//section[@data-source-file="link"]//code[text()="../outside"]'))
        links = tree.xpath('//section[@data-source-file="code.py"]//a/@href')
        self.assertIn('#code-py-L1', links)
        self.assertIn('#code-py-L2', links)

    def test_external_ranges_and_palette(self):
        self.write('source.js', 'call(name);\n')
        self.write('target.txt', 'definition\n')
        refs = {'source.js': [{'line': 1, 'start': 0, 'end': 4, 'target': 'target.txt', 'target_line': 1}]}
        (self.root / 'refs.json').write_text(json.dumps(refs))
        (self.root / 'palette.yml').write_text('light:\n  colors:\n    Name: "#123456"\ndark:\n  colors:\n    Name: "#abcdef"\n')
        tree = self.generate('--resolver', 'none', '--references', 'refs.json', '--config', 'palette.yml')
        self.assertTrue(tree.xpath('//a[@href="#target-txt-L1"]'))
        css = tree.xpath('string(//style)')
        self.assertIn('#123456', css)
        self.assertIn('#abcdef', css)
        self.assertIn('html[data-theme="dark"]', css)
        refs['source.js'][0]['end'] = 100
        (self.root / 'refs.json').write_text(json.dumps(refs))
        self.assertIn('invalid reference range', self.generate('--references', 'refs.json', success=False))
        (self.root / 'palette.yml').write_text('light:\n  colors:\n    Name: "bad"\n')
        self.assertIn('invalid light color', self.generate('--config', 'palette.yml', success=False))

    @unittest.skipUnless(shutil.which('gtags') and shutil.which('global'), 'GNU Global is unavailable')
    def test_global_cross_file_reference(self):
        self.write('math.c', 'int add(int a) { return a + 1; }\n')
        self.write('main.c', 'int main(void) { return add(2); }\n')
        self.write('ignored.c', 'int add(int a) { return a; }\n')
        tree = self.generate('--resolver', 'global', '--ignore', 'ignored.c')
        self.assertTrue(tree.xpath('//section[@data-source-file="main.c"]//a[@href="#math-c-L1"]'))
        self.assertFalse(tree.xpath('//section[@data-source-file="ignored.c"]'))
        tree = self.generate('--resolver', 'global')
        self.assertFalse(tree.xpath('//section[@data-source-file="main.c"]//a'))


if __name__ == '__main__':
    unittest.main()
