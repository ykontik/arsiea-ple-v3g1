# Copyright 2026 the cc-opus-v2 contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Regression tests for `serve.run_turn` cancellation handling (v2-5).

Before v2-5, `run_turn`'s `finally` awaited the cancelled stall watcher
under `contextlib.suppress(Exception)`; the resulting `CancelledError` (a
BaseException) escaped after every normal `claude` run and silently
cancelled the whole task right after Intake. No network, no `claude`:
`run_capped`, `run_argv` and `claude_env` are replaced by fakes.

    python3 -I -B -m unittest tests.test_run_turn -v
"""

from __future__ import annotations

import asyncio
import os
import pathlib
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import serve  # noqa: E402  pylint: disable=g-import-not-at-top
import taskbridge  # noqa: E402  pylint: disable=g-import-not-at-top


class FakeSession:

  def __init__(self):
    self.final_message = ""
    self.logs: list[str] = []

  def time_left(self):
    return None

  async def log(self, text: str) -> None:
    self.logs.append(text)

  async def send(self, message) -> None:
    pass


class RunTurnCancelTest(unittest.IsolatedAsyncioTestCase):

  def setUp(self):
    self.saved = (serve.run_capped, serve.run_argv, serve.claude_env, serve.run_with_stall_watch)
    serve.run_argv = lambda *a, **k: ["claude"]
    serve.claude_env = lambda *a, **k: {}
    self.calls = 0

  def tearDown(self):
    serve.run_capped, serve.run_argv, serve.claude_env, serve.run_with_stall_watch = self.saved

  async def _turn(self, session, max_runs=2):
    return await serve.run_turn(
        session, None, model="m", mcp_path=pathlib.Path("/x"), bridge="b",
        home="/h", system_prompt="s", user_text="u", claude_session_id="id",
        resuming=False, cap_sec=None, max_runs=max_runs,
    )

  async def test_normal_finish_does_not_cancel_the_caller(self):
    async def fake_run_capped(argv, session, **kw):
      self.calls += 1
      # like a real claude run: still going once the watcher is asleep
      await asyncio.sleep(0.05)
      session.final_message = "intake done"
      return taskbridge.Finished(code=0, stderr="")
    serve.run_capped = fake_run_capped
    serve.resume_reason_saved = serve.resume_reason
    try:
      serve.resume_reason = lambda events, done: None
      session = FakeSession()
      result = await self._turn(session)
    finally:
      serve.resume_reason = serve.resume_reason_saved
    self.assertEqual(result.final_text, "intake done")
    self.assertEqual(self.calls, 1)
    # the caller (e.g. run_stage) must keep running after run_turn returns
    await asyncio.sleep(0)
    self.assertFalse(asyncio.current_task().cancelled())

  async def test_stall_watchdog_retries_instead_of_killing_the_task(self):
    async def fake_run_capped(argv, session, **kw):
      self.calls += 1
      if self.calls == 1:
        await asyncio.sleep(10)  # stalls; the fake watchdog cancels it
      return taskbridge.Finished(code=0, stderr="")

    def fake_watch(on_line, log):
      async def watch(task):
        await asyncio.sleep(0.05)
        if self.calls == 1:
          task.cancel()
          return True
        await asyncio.sleep(10)
      return on_line, watch

    serve.run_capped = fake_run_capped
    serve.run_with_stall_watch = fake_watch
    session = FakeSession()
    await asyncio.wait_for(self._turn(session, max_runs=2), timeout=5)
    self.assertEqual(self.calls, 2)

  async def test_external_cancel_still_propagates(self):
    started = asyncio.Event()

    async def fake_run_capped(argv, session, **kw):
      started.set()
      await asyncio.sleep(10)
      return taskbridge.Finished(code=0, stderr="")

    serve.run_capped = fake_run_capped
    session = FakeSession()
    t = asyncio.ensure_future(self._turn(session))
    await started.wait()
    t.cancel()
    with self.assertRaises(asyncio.CancelledError):
      await t


if __name__ == "__main__":
  unittest.main()
