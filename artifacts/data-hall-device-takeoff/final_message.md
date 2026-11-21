I've written `output/submission.zip` with `takeoff.csv`, `locations.csv`, `bom.csv`, `register.csv` and `basis.md`. The basket total (the sum of the attribution rows) is **$17,894.34**. A script check of the zip passed: every extended price equals quantity × unit price, every purchase covers the required quantity plus 5 %, and the per-condition counts in `locations.csv` add up to the takeoff quantities. Four judgement calls below could change the counts.

**Quantities**

| Mark | Qty | Mark | Qty | Mark | Qty |
|---|---|---|---|---|---|
| R1 | 51 | R7 | 6 | F3 | 3 |
| R2 | 8 | R8 | 0 | F4 | 6 |
| R3 | 8 | J1 | 38 | F5 | 30 |
| R4 | 6 | P1 | 7 | F6 | 0 |
| R5 | 28 | F1 | 12 | D1 | 27 |
| R6 | 4 | F2 | 4 | | |

**How the counts were built**
- **Symbol finding:** I matched every E-001 legend symbol by image matching across the four device plans, the fire alarm plan and the 14 enlarged-plan views, mapped each hit to the floor-tile grid, and checked every hit by eye.
- **Match lines:** devices drawn on both sides of a match line were counted once, on the sheet that schedules them.
- **Addendum ADD-02** (7 Aug 2026, later than the sheets' 27 Jul revision): the four R1 inside the cloud on E-201 are deleted, and two R2 are added at the first two of those positions from the south.
- **Keyed notes:**
  - 8 F1 for the four column bays on each of the north and south walls.
  - 4 F1 at the exit doors D-01, D-02, D-04 and D-05.
  - 28 R5, one per CRAH unit. The drawn geometry on A-101, A-102 and M-101 shows 28; the A-601 and M-101 schedule tables still say 16.
  - 6 R7, one per PDU.
- **Unresolved symbols:** a square enclosing a diamond appears twice — E-232 PDU Gallery 2 of 7 (bay A4) and E-233 PDU Gallery 6 of 7 (bay C4). It is not in the legend, so it carries no quantity and is listed in the basis.
- **Conditions:** the E-002 types take precedence (R6 emergency, R4 isolated ground, F4 and D1 ceiling, F5 and R7 access floor). Otherwise a device in a damp area on A-102 is DAMP, and anything else takes the construction of the nearest A-102 wall centreline.
- **Assemblies:** for each type and condition I chose the cheapest items the specification permits. The catalogue has no extra-duty while-in-use hood or gasketed wet-location plate, so the basis states that requirement and the bill carries no line for it.

**Judgement calls to confirm**
1. **ADD-02 deletes the R1 only.** I kept the emergency receptacle (R6) that is also inside the cloud. If "duplex receptacles" was meant to include it, R6 drops to 3.
2. **Four R5 drawn on E-201 inside the Electrical/Entry strip are not counted.** That strip is drawn at larger scale on E-231, its devices are counted from there, and E-231 doesn't show them. If they are real, add 4 R5 in the DAMP condition.
3. **One P1 pull box on E-201 is counted as DAMP.** It sits exactly on the edge of the south-west CRAH apron, the same distance from the 2-hour partition and the south wall, so I treated the edge as inside.
4. **The F5 symbols on the plans have a coarser dashed ring than the legend symbol.** I counted them as F5 rather than as unknown symbols.

I also had to pick catalogue items for two marks with no direct match:
- **R2 (quadraplex):** the catalogue has no quadraplex item, so each R2 is two standard duplex receptacles on one box.
- **D1 (duct detector):** carried as the installation line plus a 100 mm box, with no detector material, since Division 23 supplies the detector.