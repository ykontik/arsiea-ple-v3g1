The reviewer's finding is correct, but it shows no defect: the reviewer itself says the letter handles the issue correctly, so I made no changes. The letter answers Halbray's "construction completed on 07/03/2025" by citing the enamel-strut entry in the construction record, and says we do not expect the installation to pass the 07/24/2025 final inspection as it stands.

The letter tells Imogen Strathe **we cannot confirm 07/29/2025 as things stand**, but the date can still be met if the items below are fixed and the Township gives final approval in time.

**Basis.** Kelloway Township permit EP-25-0418 covers the whole installation and says "No permitted work shall be energized before final approval." A backfeed energizes the step-up transformer T-1, switchboard CSB-1 and everything fed from it, so it needs that approval first. The final inspection is booked for 07/24/2025, and nothing has been approved yet. The agreement's backfeed term says we "may" energize, not that we must. The permit adopts the 2023 National Electrical Code (NEC), and the contractor's (Tamsworth's) construction records show problems the inspector is likely to cite:

1. **Painted mounting strut outdoors (NEC 300.6(A)(1)).** The AUX-1 panelboard and tracker controllers TC-1 to TC-8 are mounted outdoors on steel strut with only a green enamel finish. Enamel-only supports aren't allowed outdoors. Tamsworth must replace the strut and its hardware with galvanized, stainless or PVC-coated steel and re-issue drawing E-202, before 07/24.
2. **CSB-1 main breaker too small (NEC 705.28(A)/705.30(B)).** The four inverter skids put out 4 × 415 A = 1,660 A continuously. The breaker must be at least 125% of that, 2,075 A, but it is 2,000 A and isn't shown as rated for 100% continuous duty. Tamsworth must either document a 100% rating or fit a 2,500 A breaker (the 2,500 A bus and NEC 450.3(A) allow it), then revise drawing E-201, before 07/24.
3. **Arc-flash energy reduction not documented (NEC 240.87).** A breaker of 1,200 A or more needs a documented arc-flash energy reduction method and a test when first installed. The records show neither, so Tamsworth must have both ready for the inspector on 07/24.

After that, the Township's inspector (Graham Telford) has to grant final approval, with any re-inspection also before 07/29. Halbray then sends us the approval, the revised drawings, and written confirmation that all 12 inverters stay disabled. Our Commissioning team (S. Rennick) checks these and releases the job to Distribution Operations, which does the switching.

The letter says the five areas under separate review are not affected, and touches none of them. I also checked that both inverter models are on the current certified equipment list.

**Assumptions to check before it goes out:**
- **Signatory:** I signed it from S. Rennick, Commissioning, because the checklist names them as coordinator. Change it if someone else should sign.
- **NEC wording:** the project records don't reproduce the code text, so the section numbers and requirements are from my own knowledge of the 2023 NEC, not checked against a copy.
- **Item 2 could fall away:** it assumes the breaker is not 100%-rated, because the equipment schedule doesn't say. If Tamsworth shows it is, item 2 is resolved.
- **Item 3 is weaker:** it's a missing record, not a defect the records show.
- **Not raised:** I considered whether the tracker drive cable (Type TC run along the row piles) is allowed exposed. The records don't settle it, so I left it out.

**Files are in `/filesystem`:**
- Halbray_Backfeed_Reply.docx

The OpenProject work package is #47 in DER Program Backlog Review: a High-priority Task due 2025-07-28 listing the five items Halbray must settle. It is unassigned, because I didn't confirm that S. Rennick has an OpenProject account.

Finding not acted on:
- M1.P1: the finding confirms the letter already treats the 07/03/2025 "construction completed" claim as not carrying over, so there was nothing to fix.