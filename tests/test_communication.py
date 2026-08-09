

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from communication.contacts import ContactDirectory
from communication.whatsapp import CommunicationAgent


class CommunicationTests(unittest.TestCase):
    def test_resolves_possessive_contact_name_and_sends_without_exposing_number(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            contact_path = Path(temporary_directory) / "contact.md"
            contact_path.write_text("## sister\nPhone: +9779812345678\nCategory: Family\n", encoding="utf-8")
            sent: list[tuple[str, str]] = []

            def sender(phone: str, message: str, **_: object) -> None:
                sent.append((phone, message))

            submissions: list[str] = []
            agent = CommunicationAgent(ContactDirectory(contact_path), sender, lambda: submissions.append("enter"))
            result = agent.send_whatsapp_message("my sister", "hi")
            self.assertEqual(sent, [("+9779812345678", "hi")])
            self.assertEqual(submissions, ["enter"])
            self.assertEqual(result, "WhatsApp message sent to sister.")

    def test_resolves_aliases_and_minor_spelling_variations(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            contact_path = Path(temporary_directory) / "contact.md"
            contact_path.write_text("## Prasamsa didi / prass / prasamsa\nPhone: +9779812345678\n", encoding="utf-8")
            sent: list[tuple[str, str]] = []

            def sender(phone: str, message: str, **_: object) -> None:
                sent.append((phone, message))

            agent = CommunicationAgent(ContactDirectory(contact_path), sender, lambda: None)
            agent.send_whatsapp_message("Prashansa Didi", "call her to play the game")
            self.assertEqual(sent, [("+9779812345678", "call her to play the game")])
