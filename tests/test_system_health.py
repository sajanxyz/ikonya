

from __future__ import annotations

import unittest

from system.process_manager import ProcessInfo


class SystemHealthTests(unittest.TestCase):
    def test_process_info_is_typed(self) -> None:
        item = ProcessInfo(12, "editor.exe", 512.5, 1.0)
        self.assertEqual(item.pid, 12)
        self.assertEqual(item.name, "editor.exe")
