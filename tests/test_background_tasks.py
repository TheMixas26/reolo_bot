from __future__ import annotations

import asyncio
import logging
import unittest

from core.tasks import cancel_background_tasks, create_background_task


class BackgroundTaskTests(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        await cancel_background_tasks()

    async def test_unhandled_failure_is_logged(self):
        async def fail():
            raise RuntimeError("task failed")

        logger = logging.getLogger("test.background_tasks")
        with self.assertLogs(logger, level="ERROR") as captured:
            task = create_background_task(fail(), name="failing-task", logger=logger)
            result = await asyncio.gather(task, return_exceptions=True)

        self.assertIsInstance(result[0], RuntimeError)
        self.assertIn("Background task failing-task failed", captured.output[0])

    async def test_shutdown_cancels_running_tasks(self):
        started = asyncio.Event()

        async def wait_forever():
            started.set()
            await asyncio.Event().wait()

        task = create_background_task(
            wait_forever(),
            name="long-running-task",
            logger=logging.getLogger("test.background_tasks"),
        )
        await started.wait()

        await cancel_background_tasks()

        self.assertTrue(task.cancelled())


if __name__ == "__main__":
    unittest.main()
