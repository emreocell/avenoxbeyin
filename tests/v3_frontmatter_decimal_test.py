"""A header rewrite must not change a decimal the person did not touch (`3.10` is not `3.1`)."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'template/.claude/scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
from beyin_v3_sync import parse
from v3_package_helpers import isolated_env


class YamlDecimalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.vault, self.state = Path(self.tmp.name) / 'vault', Path(self.tmp.name) / 'state'
        for folder in ('tasks', 'notes'):
            (self.vault / folder).mkdir(parents=True)
        self.env = isolated_env(Path(self.tmp.name) / 'home')

    def cli(self, *args, request=None):
        run = subprocess.run([sys.executable, str(ROOT / 'scripts/beyin_v3.py'), '--vault', str(self.vault),
                              '--state', str(self.state), '--json', *args],
                             input=None if request is None else json.dumps(request),
                             capture_output=True, text=True, encoding='utf-8', env=self.env, timeout=30)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        return json.loads(run.stdout)

    def test_decimals_that_would_change_stay_text_and_others_stay_numbers(self):
        for written, expected in (('3.10', '3.10'), ('2.50', '2.50'), ('-1.20', '-1.20'),
                                  ('12345678901234567.5', '12345678901234567.5'), ('3.10 # sürüm', '3.10'),
                                  ('1.5', 1.5), ('2.0', 2.0), ('1.5e3', 1500.0), ('7', 7)):
            with self.subTest(written=written):
                metadata, _ = parse(f'---\nx: {written}\n---\nGövde.\n')
                self.assertEqual((metadata['x'], type(metadata['x'])), (expected, type(expected)))
        metadata, _ = parse('---\nx: [1.10, 2]\ny:\n  z: 3.10\n---\nGövde.\n')
        self.assertEqual(metadata, {'x': ['1.10', 2], 'y': {'z': '3.10'}})

    def test_task_update_keeps_the_untouched_decimal(self):
        task = self.vault / 'tasks/yukseltme.md'
        task.write_text('---\nid: yukseltme\nkind: task\nrevision: 1\nstatus: active\nowner: deniz\n'
                        'facts:\n  surum: 3.10\n---\nGövde.\n', encoding='utf-8')
        self.cli('sync')
        self.cli('task-update', '--file', '-',
                 request={'id': 'yukseltme', 'expected_revision': 1, 'changes': {'status': 'waiting'}})
        self.assertIn('"surum": "3.10"', task.read_text(encoding='utf-8'))

    def test_homepage_write_back_keeps_the_untouched_decimal(self):
        source = self.vault / 'notes/sunucu.md'
        source.write_text('---\nid: sunucu\nproject: ev\nfacts:\n  surum: 3.10\n  durum: bekliyor\n---\nGövde.\n',
                          encoding='utf-8')
        self.cli('sync')
        self.cli('homepage-create', '--file', '-', request={
            'source': 'notes/ana.md', 'expected_sha256': None, 'title': 'Ana', 'project': 'ev',
            'selections': [{'source': 'notes/sunucu.md',
                            'fields': [{'field': 'facts.durum', 'label': 'Durum', 'editable': True}]}]})
        page = self.vault / 'notes/ana.md'
        page.write_text(page.read_text(encoding='utf-8').replace('-->bekliyor<!--', '-->yapıldı<!--'),
                        encoding='utf-8')
        self.assertEqual(self.cli('sync')['workspace_homepages']['updated'], 1)
        written = source.read_text(encoding='utf-8')
        self.assertIn('"durum": "yapıldı"', written)
        self.assertIn('"surum": "3.10"', written)


if __name__ == '__main__':
    unittest.main()
