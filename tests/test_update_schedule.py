import unittest
from unittest.mock import Mock, patch

from surfaceloom import updates


class UpdateScheduleTest(unittest.TestCase):
    def test_check_runs_on_start_and_every_thirty_seconds(self):
        same = "1" * 40
        newer = "2" * 40
        processes = (self.process(same), self.process(newer), self.process(same))
        with patch.object(updates.time, "monotonic", return_value=0) as clock:
            with patch.object(updates.subprocess, "Popen", side_effect=processes) as start:
                checker = updates.UpdateCheck(same)
                self.assertEqual(start.call_count, 1)
                checker.poll()
                clock.return_value = 29
                checker.poll()
                self.assertEqual(start.call_count, 1)
                self.assertEqual(checker.wait_ms(), 1000)
                clock.return_value = 30
                checker.poll()
                checker.poll()
                self.assertEqual(start.call_count, 2)
                self.assertEqual(checker.available, newer)
                clock.return_value = 60
                checker.poll()
                checker.poll()
                self.assertEqual(start.call_count, 3)
                self.assertIsNone(checker.available)
                checker.close()
                clock.return_value = 90
                checker.poll()
                self.assertEqual(start.call_count, 3)
                self.assertEqual(checker.wait_ms(), -1)

    def test_failed_check_is_retried_without_hiding_an_available_update(self):
        same = "1" * 40
        newer = "2" * 40
        failed = Mock(returncode=1)
        failed.poll.return_value = 1
        failed.communicate.return_value = ("", None)
        with patch.object(updates.time, "monotonic", return_value=0) as clock:
            with patch.object(updates.subprocess, "Popen",
                              side_effect=(self.process(newer), failed, self.process(same))):
                checker = updates.UpdateCheck(same)
                checker.poll()
                clock.return_value = 30
                checker.poll()
                checker.poll()
                self.assertEqual(checker.available, newer)
                clock.return_value = 60
                checker.poll()
                checker.poll()
                self.assertIsNone(checker.available)

    @staticmethod
    def process(revision):
        process = Mock(returncode=0)
        process.poll.return_value = 0
        process.communicate.return_value = (f"{revision}\t{updates.REF}\n", None)
        return process
