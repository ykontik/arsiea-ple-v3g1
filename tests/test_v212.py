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
"""v2-12 tests (synthetic only): scope binding and source kind in the register.

    python3 -I -B tests/test_v212.py -v
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pfu  # noqa: E402  pylint: disable=g-import-not-at-top


def req(rid, **kw):
  base = {
      "id": rid, "source": "s", "statement": "x", "value": 5, "units": "u",
      "hard_or_soft": "hard", "check_method": "m",
  }
  base.update(kw)
  return base


def errors_for(**kw):
  return pfu.validate_register({"requirements": [req("R1", **kw)]})


class ScopeBindingTest(unittest.TestCase):

  def test_scope_mismatch_forces_not_established(self):
    errs = errors_for(applies_to="item A", value_from="item B", scope_match=False)
    self.assertTrue(any("scope_match is false" in e for e in errs))
    errs = errors_for(applies_to="item A", value_from="item B", scope_match=False,
                      evidence="established")
    self.assertTrue(any("scope_match is false" in e for e in errs))

  def test_scope_mismatch_with_not_established_and_text_is_valid(self):
    self.assertEqual(
        errors_for(scope_match=False, evidence="not_established",
                   if_not_established="state it as undetermined; show the figure for reference only"),
        [])

  def test_scope_match_true_or_absent_is_fine(self):
    self.assertEqual(errors_for(scope_match=True, applies_to="a", value_from="a"), [])
    self.assertEqual(errors_for(), [])

  def test_scope_fields_must_have_the_right_types(self):
    self.assertTrue(errors_for(scope_match="no"))
    self.assertTrue(errors_for(applies_to=5))


class SourceKindTest(unittest.TestCase):

  def test_external_norm_needs_an_evidence_status(self):
    errs = errors_for(source_kind="external_norm")
    self.assertTrue(any("external_norm" in e for e in errs))

  def test_external_norm_not_established_needs_its_text(self):
    errs = errors_for(source_kind="external_norm", evidence="not_established",
                      rule_as_understood="the rule requires X")
    self.assertTrue(any("if_not_established" in e for e in errs))
    self.assertEqual(
        errors_for(source_kind="external_norm", evidence="not_established",
                   rule_as_understood="the rule requires X",
                   if_not_established="state that the rule applies and is to be confirmed"),
        [])

  def test_external_norm_established_is_valid(self):
    self.assertEqual(errors_for(source_kind="external_norm", evidence="established", rule_as_understood="the rule requires X"), [])

  def test_other_kinds_and_bad_values(self):
    self.assertEqual(errors_for(source_kind="record"), [])
    self.assertEqual(errors_for(source_kind="implied"), [])
    self.assertTrue(errors_for(source_kind="rumour"))


class ReviewExtensionTest(unittest.TestCase):

  def test_review_may_add_norm_requirements_and_scope_fields(self):
    first = {"requirements": [req("R1")]}
    new = {"requirements": [
        req("R1", applies_to="a", value_from="a", scope_match=True),
        req("R2", source_kind="external_norm", evidence="not_established",
            rule_as_understood="the rule requires X",
            if_not_established="state that it applies and is to be confirmed"),
    ]}
    self.assertEqual(pfu.validate_register(new), [])
    self.assertEqual(pfu.register_extension_errors(first, new), [])


if __name__ == "__main__":
  unittest.main()
