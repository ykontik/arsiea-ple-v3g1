The note is at `/filesystem/CFDME-2025-041_resolution_note_revA.docx`, and its answer is that Item 4 can't close as presented. Everything comes from records already on the file server; nothing was re-run. The independent check agreed with all seven of the note's findings. The only change I made is a new section 7: a short table listing each check on file, what it assumes, whether that holds here, and the decision.

**Where the index lands.** For the result the report rests on (the fine grid of the three-grid study), D*/dx is about **30**, not the 7.5 the report states.
- **Plume length scale:** heat release is 30.1 MW. Recomputing D* gives 3.742 m; the record says 3.76 m, a small arithmetic slip that doesn't matter.
- **Cell size:** the report's 7.5 uses the 0.5 m background cell. The fire-source zone has two extra refinement levels, so its cells are 0.125 m (0.1246 m from the smallest cell volume in the mesh check).
- **Band:** the index is 29.9–30.0, so our 5–10 band is **not met** because it is too high. The coarse and medium grids give 15 and 21, so no grid is in band.

**What our acceptance rests on.** It rests on our own QA Verification Standard rev 3 §5, which Marguerite wrote. The two outside references behind its tests (Pope, NIST SP 1018) aren't in the Standards Digest or among our licensed standards. With the index out of band, acceptance falls back on the resolved-energy (Pope) test alone: 84 % against an 80 % floor, from one probe on one grid. Marguerite has two decisions:
- **End use.** The standard expects both tests to pass for life-safety work. The SOW's purpose is a public claim that the client's homes are more fire-resistant than wood-frame houses, so I recommend she treat it as life-safety. In that case the Pope result alone isn't enough.
- **Index above the band.** The standard gives compute cost as its only reason for the upper limit, but its wording is still "shall fall in the band". I recommend no waiver on the checklist; if she wants to accept a high index, it should be a recorded interpretation of her standard.

**Was the 84 % taken where the index applies?** No. The probe sits on the plume axis about 2.8 m above the source, inside the 0.125 m zone. The reported 7.5 describes the 0.5 m cells around that zone. Four things are not on the server:
- the zone's dimensions and the probe coordinates (the fine-grid case's mesh and probe settings files would settle these);
- the averaging window (the probe time series would settle it);
- which wind case the study ran.

**Ambient values.** They don't represent the site. D* was computed for sea level at 20 °C, while the site is 35–42 °C at about 750 m elevation. Once air density is matched to the site, temperature cancels out. The lower air pressure at elevation raises D* about 3.6–3.7 %, to 3.88 m, which puts the index at about 31. The verdict doesn't change.

**Claims on file that don't hold here** (section 7 of the note):
- The study's "in band, passes both tests" and the scoping memo's "7.5" both assume 0.5 m cells in the plume. The fire zone is 0.125 m, so neither conclusion applies to this mesh; both should be marked superseded.
- The mesh log's claim that the 7.52 basis carries over to the production mesh isn't supported by any other document. The log's own refinement settings contradict it (0.25 m and 0.125 m cells in the plume, giving an index of about 15–31). The production mesh settings and a cell-size map over the plume would settle it, and rev B shouldn't claim carry-over.

**What would settle Item 4:**
1. Marguerite makes the two decisions above. If she rules it life-safety work, the item can't close on what's on file. It would need either new work (fire-zone cells of about 0.39–0.78 m plus a Pope check on that mesh) or an escalation with release held.
2. Otherwise it can close on the Pope test alone, once:
   - the report's Verification section states the corrected values in the body;
   - the existing fine-grid mesh and probe files are copied from the cluster into the project folder;
   - the three-grid table is moved to an appendix labelled as a sensitivity study;
   - the "7.5" statements are marked superseded.

Assumptions:
- I took the fine-grid study as the result the report rests on, because no production LES output exists.
- The fire-zone cell size is inferred from the stated refinement and the mesh check, because the zone geometry file isn't on the server.
- The site elevation comes only from the windload basis memo, with standard-atmosphere pressure and dry air.
- I used the current revisions: QA Verification Standard rev 3, Modeling Standard rev 4, Report rev B.
- The note is dated today, 11/18/2026.

Findings I did not act on:
- 1 (index ≈ 30): it agrees with the note. I only added the 30.0 figure from the 0.1246 m cell edge in section 7.
- 2, 3, 4 (premises that differ): they agree with the note; section 7 now states each one plainly.
- 5, 6, 7 (premises not established): the note already named them and what would establish them; section 7 restates this.