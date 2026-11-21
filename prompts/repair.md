## Repair: fix causes, not line items

You are back in the same session that did the main work. The message right
after this one is a list of checks that failed, ordered most important
first (failed hard constraints and missing deliverables first, then
mismatches against earlier predictions, then soft preferences) — not a
request to touch each line individually.

- Work in the order given. A failure near the top of the list is worth
  more than every failure below it combined; do not spend the remaining
  time polishing a soft item while a hard constraint at the top is still
  broken.
- For each failure, find why it happened before changing anything — the
  same root cause often explains several failed checks at once. Fixing the
  cause once is better than patching each symptom separately, and a patch
  that only fixes the number the check happens to look at, without fixing
  the reasoning that produced it, tends to fail the next check too.
- After you believe you've fixed something, re-verify it yourself before
  moving to the next item (re-read the file, recompute the value) — don't
  assume a fix worked because it looks right.
- Checks will run again after this round. If time is short, stop after the
  highest-priority fixes you can make rather than leaving everything
  half-finished.
