from __future__ import annotations

import types
import unittest

from tests.support import isolated_project_imports


class MemberDepartureTests(unittest.TestCase):
    def test_classifies_voluntary_and_admin_departures(self):
        with isolated_project_imports():
            handlers = __import__(
                "plugins.core_plugin.handlers",
                fromlist=["get_member_departure_reason"],
            )

            left = types.SimpleNamespace(
                old_chat_member=types.SimpleNamespace(status="member"),
                new_chat_member=types.SimpleNamespace(status="left"),
            )
            kicked = types.SimpleNamespace(
                old_chat_member=types.SimpleNamespace(status="member"),
                new_chat_member=types.SimpleNamespace(status="kicked"),
            )
            unchanged = types.SimpleNamespace(
                old_chat_member=types.SimpleNamespace(status="member"),
                new_chat_member=types.SimpleNamespace(status="member"),
            )

            self.assertEqual(handlers.get_member_departure_reason(left), "left")
            self.assertEqual(handlers.get_member_departure_reason(kicked), "kicked")
            self.assertIsNone(handlers.get_member_departure_reason(unchanged))


if __name__ == "__main__":
    unittest.main()
