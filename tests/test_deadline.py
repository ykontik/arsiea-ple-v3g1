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
"""Deadline-mode tests (v2-10): the Worker and Repair never eat the Finalize window.

No model, no network. Pure `pfu` time functions plus `run_worker_with_repair`
driven by a fake clock.

    python3 -I -B tests/test_deadline.py -v

The serve-dependent tests need `websockets` (the harness venv on iMac).
"""

from __future__ import annotations

import asyncio
import os
import pathlib
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pfu  # noqa: E402  pylint: disable=g-import-not-at-top

try:
  import serve  # noqa: E402  pylint: disable=g-import-not-at-top
except ImportError:
  serve = None

SIX_HOURS = 6 * 3600.0


class TimeMathTest(unittest.TestCase):

  def test_final_window_is_ten_percent_with_a_floor(self):
    self.assertEqual(pfu.final_window_sec(SIX_HOURS), 2160.0)
    self.assertEqual(pfu.final_window_sec(1000.0), 300.0)

  def test_reserve_is_twenty_percent_with_a_floor(self):
    self.assertEqual(pfu.check_reserve_sec(SIX_HOURS), 4320.0)
    self.assertEqual(pfu.check_reserve_sec(1000.0), 600.0)

  def test_worker_cap_leaves_final_window_and_reserve(self):
    left = SIX_HOURS - 1200  # after Intake/Goals/Plan
    cap = pfu.worker_cap_sec(left, 2160.0, 4320.0)
    self.assertEqual(cap, left - 2160.0 - 4320.0)
    # Worker deadline + reserve + final window == time left
    self.assertEqual(cap + 4320.0 + 2160.0, left)

  def test_worker_cap_on_a_tiny_budget_splits_what_is_left(self):
    # 800 - 300 - 600 < 0, so half of what is left after the Finalize window
    self.assertEqual(pfu.worker_cap_sec(800.0, 300.0, 600.0), 250.0)
    self.assertEqual(pfu.worker_cap_sec(1000.0, 300.0, 600.0), 100.0)

  def test_worker_cap_never_below_a_minute(self):
    self.assertEqual(pfu.worker_cap_sec(310.0, 300.0, 600.0), 60.0)

  def test_emergency_mode_threshold(self):
    self.assertTrue(pfu.emergency_mode(899.0, 300.0))
    self.assertFalse(pfu.emergency_mode(901.0, 300.0))


class FakeSession:

  def __init__(self, left):
    self.instruction = "brief"
    self.left = left
    self.final_message = ""
    self.logs = []
    self.written = {}

  def time_left(self):
    return self.left

  async def log(self, text):
    self.logs.append(text)

  async def write_file(self, path, data):
    self.written[path] = data


@unittest.skipIf(serve is None, "needs websockets")
class WorkerAndRepairDeadlineTest(unittest.IsolatedAsyncioTestCase):

  def setUp(self):
    self.saved = {n: getattr(serve, n) for n in (
        "run_turn", "run_checker_stage", "exec_checks", "generic_check_log",
        "system_prompt", "system_prompt_multi", "_checks_or_infra_failure",
        "checks_with_predictions")}
    self.caps = []
    self.exec_calls = 0
    self.session = None
    self.worker_burns = 0.0
    self.repair_burns = 0.0

    async def fake_run_turn(session, relay, **kw):
      self.caps.append(kw["cap_sec"])
      first = len(self.caps) == 1
      burn = self.worker_burns if first else self.repair_burns
      cap = kw["cap_sec"]
      r = serve.TurnResult()
      r.any_turns = True
      r.claude_session_id = "sid"
      if cap is not None and burn > cap:
        burn = cap
        r.timed_out = True
      if session.left is not None:
        session.left -= burn
      return r

    async def fake_checker(*a, **k):
      return None

    async def fake_exec_checks(session, timeout_sec=300):
      self.exec_calls += 1
      return [{"id": "R1", "pass": False, "kind": "hard", "observed": self.exec_calls}], True

    serve.run_turn = fake_run_turn
    serve.run_checker_stage = fake_checker
    serve.exec_checks = fake_exec_checks
    serve.generic_check_log = lambda s, c: asyncio.sleep(0)
    serve.system_prompt = lambda *a, **k: "p"
    serve.system_prompt_multi = lambda *a, **k: "p"
    serve._checks_or_infra_failure = lambda raw, ok: raw
    serve.checks_with_predictions = lambda checks, plan, notes=None: checks

  def tearDown(self):
    for n, v in self.saved.items():
      setattr(serve, n, v)

  async def _run(self, left):
    self.session = FakeSession(left)
    final, reserve = pfu.final_window_sec(SIX_HOURS), pfu.check_reserve_sec(SIX_HOURS)
    await serve.run_worker_with_repair(
        self.session, None, model="m", mcp_path=pathlib.Path("/x"), bridge="b",
        home="/h", apps={}, register={}, goals={}, plan=None, lessons=[],
        mode=pfu.Mode(name="struct"), final_sec=final, max_repair_rounds=10,
        reserve_sec=reserve)
    return final, reserve

  async def test_worker_is_capped_before_the_reserve(self):
    # the Worker would run 10 hours
    self.worker_burns = 10 * 3600.0
    final, reserve = await self._run(SIX_HOURS - 1200)
    self.assertAlmostEqual(self.caps[0], SIX_HOURS - 1200 - final - reserve)
    # the cap is what ended it, not the session deadline
    self.assertTrue(any("Worker stopped at its time cap" in t for t in self.session.logs))
    # and what is left is exactly the reserve plus the Finalize window
    self.assertAlmostEqual(self.session.left, reserve + final, places=3)

  async def test_checker_still_runs_after_a_capped_worker(self):
    self.worker_burns = 10 * 3600.0
    await self._run(SIX_HOURS - 1200)
    self.assertGreaterEqual(self.exec_calls, 2)  # the loop's check and the final one

  async def test_repair_turn_leaves_the_finalize_window_free(self):
    self.worker_burns = 600.0
    self.repair_burns = 10 * 3600.0
    final, _ = await self._run(SIX_HOURS - 1200)
    repair_caps = self.caps[1:]
    self.assertTrue(repair_caps)
    self.assertTrue(all(c is not None for c in repair_caps))
    # the first Repair turn was cut so that exactly the Finalize window remained
    self.assertAlmostEqual(self.session.left, final, places=3)

  async def test_final_check_runs_even_when_already_inside_the_window(self):
    # almost no time left when the Worker starts: no Checker/Repair, but Finalize still checks
    self.worker_burns = 10.0
    await self._run(400.0)
    self.assertGreaterEqual(self.exec_calls, 1)
    self.assertTrue(any("finalize check" in t for t in self.session.logs))

  async def test_untimed_task_is_not_capped(self):
    self.session = FakeSession(None)
    await serve.run_worker_with_repair(
        self.session, None, model="m", mcp_path=pathlib.Path("/x"), bridge="b",
        home="/h", apps={}, register={}, goals={}, plan=None, lessons=[],
        mode=pfu.Mode(name="struct"), final_sec=300.0, max_repair_rounds=1,
        reserve_sec=600.0)
    self.assertIsNone(self.caps[0])


if __name__ == "__main__":
  unittest.main()
