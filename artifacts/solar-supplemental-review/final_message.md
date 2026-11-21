The memo is updated. **Screen D passes**, but the **disposition is now advance to study agreement**. The agreement is scoped to Screens A, B, C and E (feeder DER penetration, voltage/flicker, short-circuit, substation reverse power), not to the minimum-load screen that v1 failed. That replaces the "advance without study agreement" in my first version.

**Final summary**

The memo is `Bramwick_Commons_Screen_Memo.docx` (doc no. IS-BRAM-2025-07-14, v2). It supersedes the countersigned v1 memo (IS-BRAM-2025-06-25), as SRP-3 §4 requires when a recalculated minimum disagrees with an earlier one.

**Minimum-load screen (Screen D): passes**
- I worked from the ALN-214 AMI export for 07/01/2024–06/30/2025, the last 12 complete calendar months. It is complete at the 15-minute cadence: 35,040 intervals.
- Of the 8,760 intervals between 10:00 and 16:00, the lowest is **2,400 kW**, at 11:30 on 02/12/2025. 1,800 kW requested ≤ 2,400 kW, so it passes with 600 kW to spare.
- No intervals were excluded, because the records show no outage or switching on ALN-214.
- The result holds in every variation I tried:
  - excluding the one-off 02/12 dip gives 2,418 kW;
  - reading the timestamps as local or standard time gives 2,400 kW either way;
  - hourly averages give 2,604 kW.

**Why v1 no longer stands**
- **Overnight reading.** v1's 1.1 MW is the single 03:45 reading on 03/23/2025, outside the 10:00–16:00 window.
- **Wrong cadence and window.** v1 used 60-minute data over 06/24/2024–06/24/2025. The record and §4 call for 15-minute data over complete calendar months.

Because all three inputs differ from the record, v1's minimum, its fail result and the study agreement it drew from that fail don't carry over. The memo now says so in those words.

**The other four screens: undecidable on the record**
SRP-3 §3 requires every screen to be evaluated, so each one is now assessed against the record and marked inconclusive:
- **A (penetration):** DIS-01 sets no numeric threshold, and the existing-DER register has no feeder field.
- **B (voltage/flicker):** the 12/2023 feeder planning study isn't in the file.
- **C (short-circuit):** no protective-device ratings or fault-duty data are on file.
- **E (reverse power):** no data on the Larkspur Ridge substation transformer is on file.

SRP-3 §2 says an inconclusive screen goes to a study agreement rather than a pass or fail, which gives the disposition above.

**Actions in the memo**
- Flag v1 as superseded and add a cross-reference on its cover.
- File this memo by 07/21/2025.
- Remove the failed-screen flag on ALN-214.
- Re-scope the Study Agreement package to Screens A, B, C and E before it goes to the applicant, or replace it if it was already sent.
- Notify the applicant of the corrected minimum-load result.
- Keep the hold on advancement until the Study Agreement is executed.
- Protection and telemetry requirements still apply.

**Assumptions and gaps**
- **No application number.** Bramwick doesn't appear in the 07/14/2025 active or on-hold queue reports, and v1 gives none. The DER Program Office needs to enter it before filing.
- **The 1.8 MW is taken from v1.** The application itself wasn't in the files; any size up to 2,400 kW still passes the minimum-load screen.
- **Time basis.** The export doesn't say whether its times are local or standard; it makes no difference to the result.
- **Signatures are left blank** for the reviewing engineer and for Meera Vellanki.
- **Save location.** `/filesystem/exports/` isn't writable, so the file is at the top level of the task files.

**Findings not acted on**
- Finding 1 was correct and is fixed as described above.
- Findings 2–4: none needed a correction, because the memo already marked each of those inputs as differing. I only added the explicit "does not carry over" statement.

Files are in /filesystem:
- Bramwick_Commons_Screen_Memo.docx