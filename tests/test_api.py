import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from backend.api import read_csv_safe


class AlertSnapshotTests(unittest.TestCase):
    def read(self, content):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'alerts.csv'
            path.write_text(content)
            return read_csv_safe(path).to_dict('records')

    def test_updated_count_replaces_old_payload(self):
        rows = self.read('user_id,count,time,diff\na,3,10,1\na,3,20,-1\na,4,20,1\n')
        self.assertEqual(rows, [dict(user_id='a', count=4)])

    def test_duplicates_and_withdrawals(self):
        rows = self.read('user_id,time,diff\na,1,1\na,2,1\nb,1,1\nb,2,-1\nc,3,-1\n')
        self.assertEqual(rows, [dict(user_id='a')] * 2)

    def test_plain_csv_and_empty_file(self):
        self.assertEqual(self.read('user_id,time\na,10\n'), [dict(user_id='a', time=10)])
        self.assertEqual(self.read(''), [])
