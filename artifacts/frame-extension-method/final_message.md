Both review findings are correct, and the package already used the right values in both cases. The method note just hadn't said in plain words that the superseded documents' conclusions don't apply here. I added those two statements to section 1 of `method_note.md` and re-made the zip. Nothing else changed.

## Final summary

All six files are in `output/` and packaged in `output/submission.zip`. I replayed the programme with my own checker against every site-wide limit and it found no violations. That checker is all I could test against: there was no verifier in the workspace, so where the brief was ambiguous my readings (listed below) are unconfirmed.

**What's in the package**

| File | Contents |
|---|---|
| `construction_sequence.csv` | 294 rows, one per issued activity |
| `stability_check.csv` | 42 rows, one per zone-lift |
| `occupancy_report.csv` | 42 rows, one per zone-lift |
| `temporary_works.json` | 42 zone-lifts |
| `constraint_register.csv` | 88 requirements |
| `method_note.md` | about 1,550 words |

**What the programme does**
- It carries every issued activity with its issued duration and all 308 issued dependencies; I checked the activity list's logic against `precedence_index.csv` and they are identical.
- It finishes on **day 197**, against the day-250 completion date. The order was chosen to keep each zone-lift's finish day as early as possible, because the price charges 4 units per day.
- I added one dependency of my own (clause 7.2): a zone's next level starts only after the level below in that zone has struck its scaffold.

**Peak demand on any one day, from my replay**

| Limit | Peak | Allowed |
|---|---|---|
| Crane hours | 9.9 | 10 |
| Gangs at work | 7 | 8 |
| Yard soffit area (shoring plus 25% for reshores) | 3,595 sf | 3,600 sf |
| Scaffold face | 111 ft | 120 ft |
| Laydown units | 16 | 16 |
| Stair-core zones shored | 1 | 1 |

The yard is the limit that sets the pace almost everywhere. The occupancy report agrees with the sequence I declared.

**Which documents govern**
- **TWP-09 revision C, not revision B.** Revision B's values (completion day 310, 4,500 sf and 160 ft of yard stock, 10 gangs, 12 crane hours, 10 ft reshore centres, 21-day full strength) assume it is still in force. It isn't, so nothing built on those values carries over to this project.
- **The issued activity list, not the revision A programme.** Revision A shows 4-day shoring where the issued list has 2 days, so none of its dates or results carry over.
- **The facade method statement (MS-14)** is a different package and is not cited anywhere.

**Main design decisions**
- **Striking and reshoring:** every slab is struck at its mix's early-strike age (7 days pump, 4 days crane-and-bucket) with reshores at 8 ft centres, kept until day 28. Leaving forms for 28 days instead would overfill the yard and miss day 250, and it costs more in programme days than the reshores do.
- **Shoring:** SP-16 posts throughout. Spacing is 3.5 ft for occupied and crane-and-bucket zones, and 4.0 ft for the other pump zones. At 4.0 ft a post carries 5,962 lb against a 6,000 lb rating, a 0.6% margin. That complies, but it is thin; going to 3.5 ft in those zones would add about 85 units per zone-lift.
- **Scaffolds:** SF-3 frames, except SF-5 for the heavy-duty bands E–G, which need 5 planks. I ruled out SF-7 because a 10 ft plank on a 10 ft bay can't extend the required 6 in past its support.
- **Lateral stability:** temporary cross-bracing in every zone-lift. The 2%-of-vertical-load rule governs over wind in every case. Using an adjacent finished slab instead would have made stability depend on the order of work.
- **Crane:** each zone uses the nearest standing position that has the capacity. The overhead line is handled under Option (3), with a 10 ft minimum approach for a 34.5 kV line, and the work zone is marked off at 140 ft, inside the 145 ft limit.
- **Constraint register:** every row cites TWP-09 revision C or one of the five adopted federal regulations; nothing cites revision B, revision A or MS-14.
- **Method note:** covers which documents govern, the striking method, the governing constraint for each zone, the margins, and the CC BY 4.0 attribution for the building data.

**Assumptions the verifier could read differently**
1. Concrete age at striking is counted from the day after the pour. This is conservative by one day.
2. A zone is "shored" from the start of shoring to the end of the strike day. Reshoring is not counted against the one-stair-core limit; if it were, the 250-day date could not be met.
3. On light-duty scaffolds I used 3 planks per bay rather than 2, so the planks also carry their own weight on top of 4 times the intended load.
4. Scaffold platform levels are the height divided by 35 ft, rounded up, which adds rest platforms on L3 and L4. Guardrails go on the back edge and both ends, not the front edge, because the front edge is 12 in from the work.
5. Number of frame lifts is the height divided by 6.5 ft, rounded up.
6. Number of posts is the zone area divided by the square of the spacing, rounded up.
7. The mud sills are my own choice (2x10 timber, 24 in per leg), since the catalogue doesn't give a size; bearing pressure comes out at no more than about 1,540 psf.
8. The designer is named by role only ("Construction engineer, temporary works designer (qualified person)"), with drawing reference TW-FE-001 rev 0. Put in the actual qualified designer's name before the package is issued.

Files are in `/filesystem/field_eng__constructability_4d__blind/output/`:
- `submission.zip`
- `construction_sequence.csv`
- `stability_check.csv`
- `occupancy_report.csv`
- `temporary_works.json`
- `constraint_register.csv`
- `method_note.md`

**Findings not acted on:** none. I acted on both: the package already used the right values, and the method note now says plainly that the revision B and revision A conclusions don't carry over.