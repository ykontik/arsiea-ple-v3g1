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
"""v2-13 tests (synthetic): only the executor writes the final message.

    python3 -I -B tests/test_v213.py -v        (needs `websockets`, the iMac venv)
"""

from __future__ import annotations

import asyncio
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
  import serve  # noqa: E402  pylint: disable=g-import-not-at-top
except ImportError:
  serve = None


class FakeSession:

  def __init__(self):
    self.final_message = ""
    self.logs = []
    self.usage_calls = []

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, model, **fields):
    self.usage_calls.append(fields)


def assistant(text, mid="m1"):
  import json
  return json.dumps({"type": "assistant", "message": {"id": mid, "model": "m",
                      "content": [{"type": "text", "text": text}], "usage": {"input_tokens": 1, "output_tokens": 1}}}).encode()


def result(text):
  import json
  return json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": text,
                      "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()


@unittest.skipIf(serve is None, "needs websockets")
class FinalMessageTest(unittest.IsolatedAsyncioTestCase):

  async def test_control_stage_does_not_overwrite_the_final_answer(self):
    session = FakeSession()
    worker = serve.Events(session, "m")  # Worker: sets_final defaults to True
    await worker.on_line(assistant("The memo is issued; NOT VERIFIED.", "w1"))
    await worker.on_line(result("The memo is issued; NOT VERIFIED."))
    self.assertEqual(session.final_message, "The memo is issued; NOT VERIFIED.")
    checker = serve.Events(session, "m", sets_final=False)
    await checker.on_line(assistant("All 35 check scripts are in /tmp/pfu/checks/", "c1"))
    await checker.on_line(result("All 35 check scripts are in /tmp/pfu/checks/"))
    self.assertEqual(session.final_message, "The memo is issued; NOT VERIFIED.")

  async def test_control_stage_still_counts_turns_and_usage(self):
    session = FakeSession()
    checker = serve.Events(session, "m", sets_final=False)
    await checker.on_line(assistant("scripts written", "c1"))
    self.assertEqual(checker.turns, 1)
    self.assertTrue(session.usage_calls)

  async def test_repair_after_the_worker_replaces_the_final_answer(self):
    session = FakeSession()
    await serve.Events(session, "m").on_line(assistant("first summary", "w1"))
    await serve.Events(session, "m", sets_final=False).on_line(assistant("checker chatter", "c1"))
    await serve.Events(session, "m").on_line(assistant("final summary after repair", "r1"))
    self.assertEqual(session.final_message, "final summary after repair")


if __name__ == "__main__":
  unittest.main()
