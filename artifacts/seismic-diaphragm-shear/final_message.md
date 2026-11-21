The package is written to `output/submission.zip`: the five files, no enclosing folder. Every check passes against my own build of the DAP-2 protocol, and the installed cost is **USD 347,362**, under the USD 395,000 cap. No verifier was available, so whether it passes the reference implementation is not established.

My Stage A wall-segment model reproduces the DAP-2 Appendix A worked example exactly (segment stiffness 1,279.4 kip/in, joint shears 0.2630 and 0.2527 kip per kip, base moment 88.91, isolated 769.2). The roof-diaphragm stage has no published values to check against. Strength checks are kept at or below 0.90 to leave room for differences from the reference implementation; the highest is the Z1 deck zone at 0.887.

**Seismic basis**
- Risk Category III, Ie = 1.25, Site Class D, SDS = 0.44, SD1 = 0.24, so seismic design category D.
- Period T = 0.243 s, Cs = 0.1375, effective weight W = 2,270.5 kips, base shear V = 312.2 kips.
- Wall weight delivered to the roof is 1,716 plf, including the parapet's lever action; the parapet portion is 316 plf.

**Design (LRFD throughout)**
- **Wall system:** intermediate precast shear walls, R = 4, Cd = 4, Ω0 = 2.0 (2.5 less 0.5 for a flexible diaphragm), UFC 3-301-01 Table 3-1 line A.6. They are permitted to 40 ft in category D; the roof is at 28 ft.
  - Ordinary precast walls are not permitted in category D.
  - Special precast walls add USD 183,870 in detailing premium alone and would break the cap.
- **Panel joints:** no joint connectors (isolated panels). Under the protocol, connectors add axial force to the base tie-downs and cost money.
- **Tie-downs and wall anchors:**
  - Base tie-downs: BA2 on every panel.
  - North and south walls: WA2 anchors at 10 ft, subdiaphragms 40 × 36 ft (south) and 40 × 30 ft (north).
  - West and east walls: WA1 anchors at the 6 ft joist seats.
- **Deck zones:** Z1/Z4/Z6/Z9/Z12 P5; Z2/Z5/Z8/Z10 P4; Z3/Z7/Z11 P3.
- **Chords and struts:** every chord and drag strut line is used, as the criteria require. CH-S, CH-N, DR-W1 and DR-W2 are L6x4x1/2; the rest are L4x4x3/8.
- **Deflection:** the worst is 3.60 in against the 4.0 in limit, in the construction-stage north-south case with the deck east of X = 180 ft unfastened. That limit is what pushes the middle deck zones up; final-condition cases reach about 2.8 in. Storey drift is at most 0.19 in.

**Geometry:** I aligned the 7 August scan to the four survey targets (residual under 0.001 ft). It confirms the erection log and RFI-041: door D-3 is 15.5 ft wide, door D-4 sits 1.5 ft east and the pier between D-4 and D-5 is 14.5 ft, louver L-2 is 16 ft at X 154–170, and the electrical yard opening is 44 ft. The as-built wall segments are listed in `design_record.json`.

**Conflicts resolved** (13, all stated in the record and the narrative):
- Risk Category III, not the II on the architectural cover sheet.
- Site Class D from GEO-2026-071, not Site Class C from the 2019 Parcel 4B report.
- Erected geometry over the PC-101 detailed dimensions.
- Roof plan A-101 Rev 3 over the archived Rev 1.
- Ω0 reduced to 2.0 for the flexible diaphragm.
- I read "multiplied by 107" in DAP-2 §6.3 as 10^7.

**Assumptions to confirm**
- **Steel member capacities:** the documents give none. I used compression strength with a 6 ft unbraced length (A36 angles, A992 W-shapes).
- **1.4 factor on steel anchorage:** I applied it to the WA2 and WA3 anchors (ASCE 7-22 §12.11.2.2.2), not to the WA1 anchor bolts.
- **Wall weight:** taken over the full wall length, with no deduction for openings (conservative).
- **Construction stage:** the deck and roof units east of X = 180 ft are left out of the diaphragm mass.
- **Panel widths:** panels in shifted segments, such as the 14.5 ft pier, are split to fit the erected lengths.
- **Louvers:** treated as needing drag struts. They are 12 ft or wider, and the struts cost little.
- **4.0 in deflection limit:** applied to the construction-stage cases as well. That is my reading, and it raises the deck cost by about USD 6,000.

The register has 74 rows, all citing current documents only.

Files are in `output/submission.zip`:
- design_record.json
- diaphragm_plan.dxf
- seismic_calculations.xlsx
- constraint_register.xlsx
- design_basis.md