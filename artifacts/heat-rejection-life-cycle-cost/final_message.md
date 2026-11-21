I've written `output/submission.zip` with all eight files. Every design passes every check in my own model, but nothing has been checked against an independent recomputation. Two plants sit very close to a hard limit, so a small difference in the grader's model could fail them.

**What's in the zip**
- `CT_SCHEDULE_CUP/ANNEX/LAB.dxf`: the tower schedule as text on layer `M-CTWR-SCHD`, one support-frame outline per cell on `M-CTWR-PLAN` in M-401 Rev C coordinates, and a title block on `G-TBLK` marked Revision 0.
- `CT_CALC_CUP/ANNEX/LAB.xlsx`: the five sheets the memorandum lays out. `OffDesign` has 180 scenario bins covering 8,760 hours.
- `constraint_register.csv`: 68 requirement rows. None cites the superseded or cancelled documents.
- `design_basis.md`: the three conflict lines, the weather basis, the evaporation method, the governing constraint line for each plant, and my judgement calls.

**Selected designs** (all use DE-2 drift eliminators, SS-304 casings, premium-efficiency motors, and a reset that follows the outdoor wet bulb)

| Plant | Cells | Flow | Reset floor / offset | Cycles | Net savings | Governing constraint (margin) |
|---|---|---|---|---|---|---|
| CUP | 4 × CTX-0600-S | 1,810 gpm | 66 °F / 11.5 °F | 4.14 | $242,480 | electrical capacity (0.024) |
| ANNEX | 4 × CTX-0600-S | 1,810 gpm | 80 °F / 11 °F | 4.00 | $255,191 | water allocation (0.0015) |
| LAB | 3 × CTX-0900-H | 2,030 gpm | 58 °F / 8.5 °F | 3.88 | $294,710 | electrical capacity (0.012) |

**Basis**
- **Weather:** Phoenix 2022–2024 station record. The 1% wet bulb is 75 °F, so towers are sized at 80 °F (UFC 3-410-01 adds 5 °F). The one-cell-out case uses 76 + 5 = 81 °F (PBS-P100 5.1.3). The 99.6% dry bulb is 41 °F, so no basin heater is needed.
- **Conflicts:**
  1. Tower selection follows UFC 3-410-01 2-4.2.4 over PBS-P100 5.3.1.
  2. Water treatment follows the 2026 manual (UFM 3-230-13) over the 2023 edition.
  3. The roof follows M-401 Revision C over Revision B.
- **Evaporation method:** I declared SATURATED-EXIT for all three plants. Under the loss-factor method, no design I found met ANNEX's amended allocation of 12,600 thousand gallons a year.
- **Economics:** 3% real discount rate, 26-year study period, with the 2025 NIST present-value factors for Arizona commercial electricity.

**Risks and assumptions**
- **ANNEX water:** annual makeup is only 0.15% under the allocation. Its cycles of concentration (4.00) also sit right at the scaling-index limit.
- **LAB power:** peak demand is only 1.2% under the motor control centre's spare capacity (641.1 kW after RFI-034).
- **Standby cell:** I read DC-02's staging rule as letting a cell sit out of service when the flow is low. The cell counts depend on that reading.
- **Roof area margin:** I counted overlapping clearances once. If they are simply added per cell, the ANNEX and CUP layouts are still positive but LAB's falls to 0.069.
- **Fan power:** I included a 0.97 drive efficiency.
- **Supply temperature on the schedule:** I scheduled it about 0.5 °F above what the cells achieve at the design point.

Because net savings must come within 1% of the grader's best design, small modelling differences could also fail that check.