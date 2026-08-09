

from __future__ import annotations

import unittest

from vision.ui_detector import UiDetector


class VisionTests(unittest.TestCase):
    def test_ui_rank_prefers_exact_observed_label(self) -> None:
        self.assertEqual(UiDetector.rank("Send message", "Send message"), 1.0)
        self.assertGreater(UiDetector.rank("Send message", "Send"), UiDetector.rank("Send message", "Cancel"))
