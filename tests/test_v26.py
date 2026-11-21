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
"""v2-6 tests: register extension check, stall note, usage top-up, repair loop.

    python3 -I -B tests/test_v26.py -v

The serve-dependent tests need `websockets` (the harness venv on iMac); the
pure `pfu` tests run anywhere and the rest are skipped without it.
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
  import taskbridge  # noqa: E402  pylint: disable=g-import-not-at-top
except ImportError:  # no websockets on this interpreter
  serve = None


def req(rid, hs="hard"):
  return {
      "id": rid, "source": "s", "statement": "x", "value": None,
      "units": None, "hard_or_soft": hs, "check_method": "m",
  }


class RegisterExtensionTest(unittest.TestCase):

  def test_superset_is_fine(self):
    first = {"requirements": [req("R1"), req("R2", "soft")]}
    new = {"requirements": [req("R1"), req("R2", "hard"), req("R3")]}
    self.assertEqual(pfu.register_extension_errors(first, new), [])

  def test_dropped_id_is_an_error(self):
    first = {"requirements": [req("R1"), req("R2")]}
    new = {"requirements": [req("R1")]}
    self.assertEqual(len(pfu.register_extension_errors(first, new)), 1)

  def test_hard_downgrade_is_an_error(self):
    first = {"requirements": [req("R1")]}
    new = {"requirements": [req("R1", "soft")]}
    self.assertEqual(len(pfu.register_extension_errors(first, new)), 1)

  def test_garbage_does_not_crash(self):
    self.assertEqual(pfu.register_extension_errors({}, None), [])
    self.assertTrue(pfu.register_extension_errors({"requirements": [req("R1")]}, "x"))


class StalledNoteTest(unittest.TestCase):

  def test_empty_when_not_stalled(self):
    self.assertEqual(pfu.stalled_note(0), "")

  def test_mentions_the_count(self):
    self.assertIn("2 repair round", pfu.stalled_note(2))


class PredictionComparisonTest(unittest.TestCase):
  """v2-7: only comparable values can fail a prediction (trial3 regression)."""

  def test_text_prediction_against_an_object_is_unknown_not_failed(self):
    r = pfu.compare_prediction(
        {"id": "D1", "expected": "the archive holds five files"},
        {"files": ["a", "b"], "ok": True})
    self.assertTrue(r["pass"])
    self.assertIs(r["comparable"], False)

  def test_range_against_an_object_is_unknown(self):
    r = pfu.compare_prediction({"id": "D6", "expected": 45, "range": [36, 60]}, {"rows": 93})
    self.assertTrue(r["pass"])
    self.assertIs(r["comparable"], False)

  def test_numeric_out_of_range_still_fails(self):
    r = pfu.compare_prediction({"id": "D6", "expected": 45, "range": [36, 60]}, 93)
    self.assertFalse(r["pass"])
    self.assertNotIn("comparable", r)

  def test_free_text_against_free_text_is_unknown(self):
    long_a = "the report lists every load case with its governing combination"
    r = pfu.compare_prediction({"id": "D2", "expected": long_a}, long_a + " and more")
    self.assertTrue(r["pass"])
    self.assertIs(r["comparable"], False)

  def test_short_categorical_mismatch_still_fails(self):
    r = pfu.compare_prediction({"id": "D3", "expected": "steel"}, "aluminum")
    self.assertFalse(r["pass"])

  def test_prediction_line_in_the_error_vector_says_what_it_is(self):
    text = pfu.error_vector_text([
        {"id": "D6", "kind": "prediction", "observed": 93, "expected": [36, 60]}])
    self.assertIn("estimate differed", text)


class UnknownAccountingTest(unittest.TestCase):
  """v2-8: UNKNOWN is never counted as a confirmed pass; real signals survive."""

  def test_missing_observed_is_unknown(self):
    r = pfu.compare_prediction({"id": "D1", "expected": 5}, None)
    self.assertTrue(r["pass"])
    self.assertIs(r["comparable"], False)

  def test_counts_separate_unknown_from_passed(self):
    checks = [
        {"id": "R1", "pass": True},
        {"id": "R2", "pass": False},
        {"id": "D1", "pass": True, "comparable": False, "kind": "prediction"},
        {"id": "D2", "pass": True, "kind": "prediction"},
    ]
    self.assertEqual(
        pfu.check_counts(checks),
        {"total": 4, "passed": 2, "failed": 1, "unknown": 1})

  def test_signals_are_only_real_comparable_mismatches(self):
    checks = [
        {"id": "D6", "pass": False, "kind": "prediction", "observed": 93, "expected": [36, 60]},
        {"id": "D1", "pass": True, "comparable": False, "kind": "prediction"},
        {"id": "R1", "pass": False, "kind": "hard"},
    ]
    sig = pfu.prediction_signals(checks)
    self.assertEqual([s["id"] for s in sig], ["D6"])
    self.assertEqual(sig[0]["observed"], 93)


class FakeSession:

  def __init__(self):
    self.instruction = "brief"
    self.written = {}
    self.final_message = ""
    self.logs = []
    self.usage_calls = []

  def time_left(self):
    return None

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, model, **fields):
    self.usage_calls.append(fields)

  async def write_file(self, path, data):
    self.written[path] = data


@unittest.skipIf(serve is None, "needs websockets")
class UsageTopUpTest(unittest.IsolatedAsyncioTestCase):

  async def test_result_total_tops_up_the_placeholder_output(self):
    session = FakeSession()
    ev = serve.Events(session, "m")
    await ev.on_line(
        b'{"type":"assistant","message":{"id":"a","model":"m","content":[],'
        b'"usage":{"input_tokens":10,"output_tokens":3,"cache_read_input_tokens":100}}}')
    await ev.on_line(
        b'{"type":"result","subtype":"success","is_error":false,"num_turns":1,'
        b'"usage":{"input_tokens":10,"output_tokens":900,"cache_read_input_tokens":100}}')
    total = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0}
    for call in session.usage_calls:
      for k, v in call.items():
        total[k] += v
    self.assertEqual(total["output_tokens"], 900)
    self.assertEqual(total["input_tokens"], 110)
    self.assertEqual(total["cache_read_tokens"], 100)

  async def test_no_double_count_when_result_is_not_larger(self):
    session = FakeSession()
    ev = serve.Events(session, "m")
    await ev.on_line(
        b'{"type":"assistant","message":{"id":"a","model":"m","content":[],'
        b'"usage":{"input_tokens":10,"output_tokens":50}}}')
    await ev.on_line(
        b'{"type":"result","subtype":"success","is_error":false,'
        b'"usage":{"input_tokens":10,"output_tokens":50}}')
    self.assertEqual(len(session.usage_calls), 1)


@unittest.skipIf(serve is None, "needs websockets")
class RepairLoopTest(unittest.IsolatedAsyncioTestCase):

  def setUp(self):
    self.saved = {n: getattr(serve, n) for n in (
        "run_turn", "run_checker_stage", "exec_checks", "generic_check_log",
        "system_prompt", "system_prompt_multi", "_checks_or_infra_failure",
        "checks_with_predictions")}
    self.turns = 0
    self.texts = []

    async def fake_run_turn(session, relay, **kw):
      self.turns += 1
      self.texts.append(kw["user_text"])
      r = serve.TurnResult()
      r.any_turns = True
      r.claude_session_id = "sid"
      return r

    async def fake_checker(*a, **k):
      return None

    serve.run_turn = fake_run_turn
    serve.run_checker_stage = fake_checker
    serve.generic_check_log = lambda s, c: asyncio.sleep(0)
    serve.system_prompt = lambda *a, **k: "p"
    serve.system_prompt_multi = lambda *a, **k: "p"
    serve._checks_or_infra_failure = lambda raw, ok: raw
    serve.checks_with_predictions = lambda checks, plan, notes=None: checks

  def tearDown(self):
    for n, v in self.saved.items():
      setattr(serve, n, v)

  async def _run(self, results, max_rounds=10, plan=None, real_predictions=False):
    if real_predictions:
      serve.checks_with_predictions = self.saved["checks_with_predictions"]
      serve.generic_check_log = self.saved["generic_check_log"]
    it = iter(results)
    last = [results[-1]]

    async def fake_exec_checks(session, timeout_sec=300):
      try:
        last[0] = next(it)
      except StopIteration:
        pass
      return last[0], True

    serve.exec_checks = fake_exec_checks
    session = FakeSession()
    mode = pfu.Mode(name="struct")
    await serve.run_worker_with_repair(
        session, None, model="m", mcp_path=pathlib.Path("/x"), bridge="b",
        home="/h", apps={}, register={}, goals={}, plan=plan, lessons=[],
        mode=mode, final_sec=300.0, max_repair_rounds=max_rounds)
    return session

  async def test_stops_when_the_failing_set_stops_changing(self):
    bad = [{"id": "C1", "pass": False, "kind": "hard", "observed": 1, "expected": 2}]
    session = await self._run([bad])
    # worker + 3 repair rounds, then the stagnation exit
    self.assertEqual(self.turns, 1 + serve.MAX_STALLED_ROUNDS)
    self.assertTrue(any("unchanged" in t for t in session.logs))
    self.assertIn("previous", self.texts[-1])

  async def test_only_prediction_mismatches_do_not_keep_the_loop_alive(self):
    # trial3 regression: all requirement checks pass, only plan estimates differ
    pred = [{"id": "D6", "pass": False, "kind": "prediction", "observed": 93, "expected": [36, 60]}]
    session = await self._run([pred])
    self.assertEqual(self.turns, 1)  # the worker only, no repair round
    self.assertTrue(any("prediction mismatch" in t for t in session.logs))
    # the signal is kept even though every requirement check passed
    self.assertTrue(any("plan signal" in t for t in session.logs))
    self.assertTrue(any(p.endswith("prediction_errors.json") for p in session.written))

  async def test_prediction_mismatch_does_not_count_for_stagnation(self):
    pred = {"id": "D6", "pass": False, "kind": "prediction", "observed": 93, "expected": [36, 60]}
    real = {"id": "R1", "pass": False, "kind": "hard", "observed": 1, "expected": 2}
    session = await self._run([[real, pred], [real, pred], [pred]])
    # worker, repair after round 1, repair after round 2; round 3 has only the estimate
    self.assertEqual(self.turns, 3)

  async def test_unmatched_prediction_is_never_reported_as_all_passed(self):
    ok = [{"id": "R1", "pass": True, "kind": "hard", "observed": 1}]
    plan = {"predictions": [{"id": "X", "expected": 5}]}
    session = await self._run([ok], plan=plan, real_predictions=True)
    self.assertFalse(any("all checks passed" in t for t in session.logs))
    self.assertTrue(any("1 unknown, not confirmed" in t for t in session.logs))
    self.assertTrue(any("2 total, 1 passed, 0 failed, 1 unknown" in t for t in session.logs))

  async def test_keeps_going_past_three_rounds_while_progress_is_made(self):
    def fail(n):
      return [{"id": f"C{i}", "pass": False, "kind": "hard"} for i in range(n)]
    session = await self._run([fail(6), fail(5), fail(4), fail(3), fail(2), fail(1), []])
    self.assertGreater(self.turns, 4)
    self.assertTrue(any("all checks passed" in t for t in session.logs))


@unittest.skipIf(serve is None, "needs websockets")
class ChecksWithPredictionsTest(unittest.TestCase):

  def test_duplicate_ids_with_different_results_are_not_compared(self):
    checks = [
        {"id": "D1", "pass": True, "observed": "a"},
        {"id": "D1", "pass": True, "observed": {"files": 5}},
    ]
    plan = {"predictions": [{"id": "D1", "expected": 5}]}
    notes: list[str] = []
    out = serve.checks_with_predictions(checks, plan, notes)
    self.assertEqual(len(out), 3)  # one UNKNOWN entry added, not a comparison
    self.assertIs(out[-1]["comparable"], False)
    self.assertTrue(out[-1]["pass"])
    self.assertIn("ambiguous", out[-1]["reason"])
    self.assertEqual(pfu.check_counts(out)["unknown"], 1)
    self.assertTrue(any("share this id" in n for n in notes))

  def test_prediction_without_a_check_is_unknown_not_dropped(self):
    checks = [{"id": "R1", "pass": True, "observed": 1}]
    plan = {"predictions": [{"id": "X", "expected": 5}]}
    notes: list[str] = []
    out = serve.checks_with_predictions(checks, plan, notes)
    self.assertEqual(len(out), 2)
    self.assertEqual(out[-1]["id"], "X")
    self.assertIs(out[-1]["comparable"], False)
    self.assertEqual(
        pfu.check_counts(out), {"total": 2, "passed": 1, "failed": 0, "unknown": 1})
    self.assertTrue(any("no check" in n for n in notes))

  def test_first_value_wins_when_duplicates_agree(self):
    checks = [{"id": "D1", "pass": True, "observed": 5}, {"id": "D1", "pass": True, "observed": 5}]
    plan = {"predictions": [{"id": "D1", "expected": 5}]}
    out = serve.checks_with_predictions(checks, plan, [])
    self.assertEqual(len(out), 3)
    self.assertTrue(out[-1]["pass"])

  def test_trial3_shape_gives_no_failures(self):
    checks = [{"id": f"D{i}", "pass": True, "observed": {"problems": []}} for i in range(1, 6)]
    checks.append({"id": "D6", "pass": True, "observed": {"rows": 93}})
    plan = {"predictions": [{"id": f"D{i}", "expected": "text prediction"} for i in range(1, 6)]
            + [{"id": "D6", "expected": 45, "range": [36, 60]}]}
    notes: list[str] = []
    out = serve.checks_with_predictions(checks, plan, notes)
    self.assertEqual(len([c for c in pfu.build_error_vector(out, [])]), 0)
    self.assertTrue(any("not comparable" in n for n in notes))


@unittest.skipIf(serve is None, "needs websockets")
class SignalFileTest(unittest.IsolatedAsyncioTestCase):

  PATH = None

  def _mismatch(self):
    return [{"id": "X", "pass": False, "kind": "prediction", "observed": 9, "expected": [1, 2]}]

  async def test_resolved_mismatch_does_not_survive_in_the_file(self):
    session = FakeSession()
    await serve.record_prediction_signals(session, self._mismatch())
    path = f"{serve.PFU_DIR}/prediction_errors.json"
    self.assertIn('"X"', session.written[path])
    await serve.record_prediction_signals(session, [{"id": "R1", "pass": True}])
    self.assertEqual(session.written[path].strip(), "[]")
    self.assertTrue(any("plan signal cleared" in t for t in session.logs))

  async def test_no_signal_ever_means_no_file_and_no_noise(self):
    session = FakeSession()
    await serve.record_prediction_signals(session, [{"id": "R1", "pass": True}])
    self.assertEqual(session.written, {})
    self.assertEqual(session.logs, [])

  async def test_failed_write_is_reported_not_swallowed(self):
    session = FakeSession()

    async def boom(path, data):
      raise OSError("disk full")

    session.write_file = boom
    await serve.record_prediction_signals(session, self._mismatch())
    self.assertTrue(any("NOT written (OSError)" in t for t in session.logs))
    # and a later failed refresh warns about a stale file
    session2 = FakeSession()
    await serve.record_prediction_signals(session2, self._mismatch())
    session2.write_file = boom
    await serve.record_prediction_signals(session2, [])
    self.assertTrue(any("stale file may remain" in t for t in session2.logs))
    # logs carry ids and type names only, never observed or expected values
    self.assertFalse(any("disk full" in t or "[1, 2]" in t for t in session.logs + session2.logs))


if __name__ == "__main__":
  unittest.main()
