
import tempfile
import unittest
from pathlib import Path
from factory_storage import _write_initial_rss, write_rss, read_rss, _items


def item(guid, title):
    return f'<item><title>{title}</title><guid>{guid}</guid></item>'

def xml(items):
    return '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>' + '\n'.join(items) + '</channel></rss>'

class TestAppendOnly(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.old = [item('b', 'B'), item('a', 'A')]
        _write_initial_rss(self.root, xml(self.old))
        self.original = {p: p.read_bytes() for p in (self.root/'_includes').glob('*.xml')}

    def test_append_one(self):
        new = item('c', 'C')
        write_rss(self.root, xml([new] + self.old))
        self.assertEqual(_items(read_rss(self.root)), _items(xml([new] + self.old)))
        self.assertEqual(len(list((self.root/'_includes').glob('*.xml'))), len(self.original)+1)
        for p, data in self.original.items():
            self.assertEqual(p.read_bytes(), data)

    def test_replay_noop(self):
        write_rss(self.root, xml(self.old))
        self.assertEqual(set((self.root/'_includes').glob('*.xml')), set(self.original))
        for p, data in self.original.items():
            self.assertEqual(p.read_bytes(), data)

    def test_change_refused(self):
        with self.assertRaises(ValueError):
            write_rss(self.root, xml([item('c', 'C'), item('b', 'changed'), self.old[1]]))
        for p, data in self.original.items():
            self.assertEqual(p.read_bytes(), data)

    def test_duplicate_refused(self):
        with self.assertRaises(ValueError):
            write_rss(self.root, xml([self.old[0]] + self.old))

    def test_two_slots_refused(self):
        with self.assertRaises(ValueError):
            write_rss(self.root, xml([item('d','D'), item('c','C')] + self.old))

    def test_consecutive_appends(self):
        first = item('c', 'C')
        write_rss(self.root, xml([first] + self.old))
        archive = {p:p.read_bytes() for p in (self.root/'_includes').glob('*.xml')}
        write_rss(self.root, xml([item('d','D'), first] + self.old))
        for p, data in archive.items():
            self.assertEqual(p.read_bytes(), data)

if __name__ == '__main__':
    unittest.main()
