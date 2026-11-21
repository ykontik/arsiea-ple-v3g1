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
"""v2-14 tests (synthetic only): external rules must be stated as understood.

    python3 -I -B tests/test_v214.py -v
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pfu  # noqa: E402  pylint: disable=g-import-not-at-top


def req(rid, **kw):
  base = {
      "id": rid, "source": "s", "statement": "x", "value": None, "units": None,
      "hard_or_soft": "hard", "check_method": "m",
  }
  base.update(kw)
  return base


def errors_for(**kw):
  return pfu.validate_register({"requirements": [req("R1", **kw)]})


class RuleAsUnderstoodTest(unittest.TestCase):

  def test_external_norm_without_the_rule_is_rejected(self):
    errs = errors_for(source_kind="external_norm", evidence="not_established",
                      if_not_established="to be confirmed")
    self.assertTrue(any("rule_as_understood" in e for e in errs))

  def test_blank_rule_is_rejected(self):
    errs = errors_for(source_kind="external_norm", evidence="not_established",
                      if_not_established="to be confirmed", rule_as_understood="   ")
    self.assertTrue(any("rule_as_understood" in e for e in errs))

  def test_external_norm_with_rule_and_caveat_is_valid(self):
    self.assertEqual(
        errors_for(source_kind="external_norm", evidence="not_established",
                   if_not_established="state that the adopted text is not in the record",
                   rule_as_understood="the governing code requires continuous inspection of this work"),
        [])

  def test_other_kinds_do_not_need_it(self):
    self.assertEqual(errors_for(source_kind="record"), [])
    self.assertEqual(errors_for(source_kind="implied"), [])
    self.assertEqual(errors_for(), [])

  def test_wrong_type_is_rejected(self):
    self.assertTrue(errors_for(rule_as_understood=5))

  def test_a_review_may_add_it_to_a_new_requirement(self):
    first = {"requirements": [req("R1")]}
    new = {"requirements": [req("R1"), req("R2", source_kind="external_norm", evidence="not_established",
                                           if_not_established="confirm the edition",
                                           rule_as_understood="the standard requires X")]}
    self.assertEqual(pfu.validate_register(new), [])
    self.assertEqual(pfu.register_extension_errors(first, new), [])


if __name__ == "__main__":
  unittest.main()
