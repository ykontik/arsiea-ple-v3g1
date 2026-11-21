I fixed the one finding, and it changed the result: the programme now costs **$70,129**, up from the $46,381 I reported before. I rebuilt `output/submission.zip` and re-ran my own checks: no placeholder values, all numeric cells parse, and no rule is broken on water, power, skid, crew, sewer cap, milestone, cascade or softener. The reviewer was right. Under the spec's own rinse model, the first rinse displacement on C4–C8 is still over the 1.0 mg/L copper or zinc limit, so the cl.3.7 discharge clause makes each of those rinse streams a haul stream in full. I now haul those rinses whole. The C7 initial flush, which I had hauled only to stay under the sewer cap, goes back to the sewer.

**What I delivered:** seven files in `output/submission.zip` (flush plan, chemistry plan, acceptance matrix, schedule, resources, constraint register and MOP).

**Plan**
- **Units and flows:**

  | Circuit | Flush volume (gal) | System volume (gal) | Flushing flow | Unit |
  |---|---|---|---|---|
  | C1 | 32,983 | 32,983 | 1,182 gpm | FS-1200-A (the only unit that can deliver it) |
  | C2 | 5,596 | 7,946 | 624 gpm | FS-1200-A |
  | C3 | 6,203 | 8,553 | 721 gpm | FS-1200-A |
  | C8 | 5,791 | 5,791 | 152 gpm | FS-1200-A |
  | C4 | 5,957 | 8,537 | 361 gpm | FS-600-A |
  | C5 | 6,406 | 8,986 | 477 gpm | FS-600-A |
  | C6 | 4,227 | 5,677 | 361 gpm | FS-600-A |
  | C7 | 4,086 | 6,036 | 296 gpm | FS-600-A (the 45 kW roof panel takes only one FS-600) |

  FS-600-B is never hired, and one crew does all the work.
- **Hydrostatic tests:** C3, C5, C6 and C7 are tested at 127.5 psig for 120 minutes. CX-02 lists all eight circuits as passed, but pressure charts are on file only for C1, C2, C4 and C8, and under 01 91 13 a result without its chart is not accepted.
- **Treatment:** polysilicate-azole on every circuit. Chloride plus sulfate in the makeup water is 860 mg/L, which rules out both nitrite programmes. The film is formed at 40–50 ppm and held 14 days (336 h). The copper circuits C4–C7 also get 10 ppm of copper inhibitor (tolyltriazole) and are held to pH 7.5–7.9.
- **Cleaning and rinse:** the alkaline cleaner on most circuits; the neutral cleaner on C6 (aluminium) and C8 (galvanized). The circuits are rinsed 6 times (C1, C2, C3, C8) or 8 times (C4–C7) to reach 676.5 µS/cm or below.
- **Turnover:** every circuit keeps its passivation charge and is topped up with softened makeup, within the softener's capacity of about 5,231 gal/day.
- **Rinse water reuse:** two cascade chains, C5→C4→C6→C7 and C1→C3→C8→C2.
- **Discharge:** the cleaning and rinse effluent of C4–C8 is hauled (180,283 gal). Everything else goes to the sewer: 348,873 gal against the 500,000 gal cap in SW-03 Rev B, which replaces the 540,000 gal in the original SW-03 and in RFI-031.
- **Schedule:** two blocks, days 0–4 and days 15–19, with the second block's top-ups on day 33. The last activity ends at hour 809, and all milestones are met.

**Cost**

| Item | Cost |
|---|---|
| Skid hire | $7,320 |
| Crew (21 shifts) | $17,220 |
| Water | $5,328 |
| Effluent (sewer and haul) | $33,567 |
| Chemicals | $6,694 |
| **Total** | **$70,129** |

**Governing constraint per circuit**

| Circuit | Governing constraint | Margin |
|---|---|---|
| C1 | Rinse endpoint (conductivity) | 0.0198 |
| C4, C5 | Rinse endpoint (conductivity) | 0.0107 |
| C6 | Rinse endpoint (conductivity) | 0.0289 |
| C2, C3, C7, C8 | Daily water limit on day 19 | 0.0047 |

The sewer cap now has a margin of 0.302, so it no longer binds any circuit.

**Judgement calls and assumptions**
- **Unsoftened water in C1 and C8:** these two circuits get no top-up, so they keep unsoftened makeup water (288 mg/L hardness, above the 250 mg/L limit). That follows the spec's own sequence and is recorded for the Engineer of Record.
- **Assumed values:** water and effluent at 68 °F, 5 ppm dispersant, and a 30-minute recirculation after passivation and at turnover.

Findings I did not act on: none.