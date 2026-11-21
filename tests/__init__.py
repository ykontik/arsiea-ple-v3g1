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

"""Makes `tests` an importable package.

Review minor: without this, plain `python3 -m unittest` / `python3 -m
unittest discover` run from this entry's root directory find zero tests
(exit status 5) instead of the suite's 79 tests -- a silent false
negative, not a clear error. `python3 tests/test_pfu.py -v` and
`python3 -m unittest discover -s tests` (both documented in README.md)
still work the same either way.
"""
