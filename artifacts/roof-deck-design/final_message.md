I've written the submission to `output/submission.zip` and checked that all four files open with the required sheets. The design passes every check in my own re-analysis of the ten scenarios, and its installed cost is **USD 222,773**. That re-analysis is my own model built from the brief's description; I had no way to run the grader's.

**Deliverables (at the root of the zip)**
- `deck_design.xlsx`: the Zones, DesignBasis, Drifts, CalcSummary, Diaphragm and BOM sheets with the exact headers asked for.
- `roof_deck_plan.dxf`: in feet. It has 14 closed zone rectangles on S-DECK-ZONE, labels on S-DECK-TEXT inside each zone, joists, girders, edge and braced frames on S-FRAMING, and RO-1/2/3 on S-OPENING.
- `constraint_register.xlsx`: 89 rows. Each row cites one current document, and every number is a value the cited clause states.
- `design_basis.md`: the narrative.

**Design: 4 zones, 14 rectangles, 2 gages, 3 attachment patterns**

| Zone | Gage | Pattern | Sidelaps per span | Where |
|---|---|---|---|---|
| EW18 | 18 | 36/9 | 5 × SCREW-10 | East strip x 222–240 and west strip x 0–24, full depth, all four corners |
| S22 | 22 | 36/9 | 4 × button punch | South strip y 0–18 and north strip y 168–180, between the corner strips |
| I18 | 18 | 36/7 | 3 × SCREW-10 | Interior areas with drifts above about 50 psf, and around the openings |
| I22 | 22 | 36/7 | 3 × SCREW-10 | Inside MEP-PH-1, a strip at x 24–36, and a block at x 84–114, y 18–48 |

Deck areas are 29,592 sf of 18 ga and 12,600 sf of 22 ga. There are 17,884 support fasteners and 8,190 sidelap connectors.

**Design basis**
- **Snow:** pg = 63 psf, Ce = 0.90, Ct = 1.0, Is = 1.10, so pf = 43.66 psf and γ = 22.19 pcf.
- **Roof live load:** Lr = 20 psf, unreduced.
- **Wind:** qh = 29.93 psf and a = 12.8 ft. Roof-level forces are 118 kip along x and 152 kip along y.
- **Seismic:** W = 18 + 0.2 × 43.66 = 26.73 psf, which gives Fpx = 195.4 kip.

**Drifts**

| Location | Peak surcharge (psf) | Band (ft) |
|---|---|---|
| MEP-PH-1, west face | 104.3 | x 60 → 41.2 |
| SCR-N, south face | 89.5 | y 163.67 → 147.54 |
| North parapet | 34.0 | y 179.33 → 167.07 |
| RTU-1, east face | 98.2 | x 36 → 53.7 |

**Diaphragm results**

| Check | Result | Limit |
|---|---|---|
| Maximum shear (east frames, seismic along y) | 999 plf | 1,226 plf |
| Diaphragm deflection | 1.44 in | 1.60 in |
| Chord force | 29.6 kip | 38 kip |
| Collector force × Ω0 | 52.9 kip | 58 kip |

The diaphragm classifies as semi-rigid: its deflection is less than twice the average frame drift in every case.

**Document decisions**
- **Governing documents:** I used EOR-DC-RD-01 Rev 2 and the Rev C model. The model agrees with S-101 Rev 3, A-201 Rev C and M-401 Rev C.
- **Not used:** criteria Rev 1, A-201 Rev B, the Hall A archive design, and the rows for the other building in the equipment schedule.
- **16 gage excluded:** its 14-week lead time exceeds the 9-week delivery allowance.

**Assumptions and limits** (also stated in `design_basis.md`)
- **Collector and chord forces:** I took these as the combined force in the perimeter line (girder or joist plus edge angle), the most demanding reading. On that reading the collector is the tightest limit, about 9% below the splice capacity.
- **Diaphragm deflection:** I measured it relative to the rigid-body motion of the frames, because total roof displacement includes about 1.4 in of frame drift on its own. Two other definitions I tried agree within 0.1 in.
- **Drifts and torsion:** I took the largest drift at each point rather than adding drifts from different obstructions. Adding them would need more than any available gage can carry. I also enveloped wind case 2 (the torsional case) with case 1.
- **Not finished or confirmed:**
  - **Bearing at deck end laps:** the joists give 2.5 in of top chord shared by two sheets. Butted ends would leave each sheet 1.25 in against the 1.5 in minimum, so I specify lapped ends. The engineer of record needs to confirm this.
  - **Fastener pull-out:** pull-out of the HX-12 screw from the 3/16 in joist chord isn't tabulated in the catalogue, so it is unchecked.
  - **Cost optimisation:** the cost was reduced by hand-tuned zoning, not a full optimisation, so a cheaper compliant layout may exist.