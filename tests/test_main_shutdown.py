from __future__ import annotations

import argparse
import asyncio
import unittest
from unittest.mock import patch

from tests.support import isolated_project_imports

import main


class MainShutdownTests(unittest.TestCase):
    def test_stop_event_cancels_run_and_waits_for_cleanup(self):
        cleanup_finished = asyncio.Event()

        async def fake_run(**kwargs):
            try:
                await asyncio.Event().wait()
            finally:
                cleanup_finished.set()

        async def scenario():
            stop_event = asyncio.Event()
            args = argparse.Namespace(
                skip_tests=True,
                notify_admin=False,
                all_texts=False,
            )

            with patch.object(main, "run", fake_run):
                waiter = asyncio.create_task(
                    main._run_until_stopped(args, stop_event)
                )
                await asyncio.sleep(0)
                stop_event.set()
                await waiter

            self.assertTrue(cleanup_finished.is_set())

        asyncio.run(scenario())

