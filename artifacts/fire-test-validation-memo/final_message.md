I've written the §7 validation memo as a Word document, including the short paragraph for Bianca. The straight answer is no: the companion run does not validate against the certified test.

**S = 131 min | D = 118 min | E = +13 min | u_val = ±9 min**

- **Is it the certified assembly?** Yes. Ironwood certifies 50 / 205 / 50 mm (305 mm overall), open cavity, 3.8 mm truss ties at 600 mm spacing with 25 mm embedment. The run's geometry (revC) matches every one of those, and so does the drawing.
  - The run's geometry is confirmed by the mesh log of 10/09 at 07:14. revD, which only adds a parapet, arrived at 16:12 that day and wasn't used.
  - In the run, the heated face follows the standard E119 fire curve to within 1 °C.
  - The run's panel is smaller (1830 × 2745 mm against 3050 × 3050 mm), but panel size isn't a certified parameter. I treat it as a modelling simplification inside the input uncertainty.
  - The weak spot: the run's own case setup and log aren't on the server. The only setup on file is the old non-conjugate DWA one, which couldn't have produced the run's tie and cavity temperatures.
- **Governing criterion:** single-point governs in both. The test reaches it at 118 min and the run at 131 min (crossing at 130.9 min), so the 131 min in the section 7 stub stands.
- **Experimental value:** I adopt D = 118 min from the Red Butte report, which is what Ironwood certified on.
- **Bianca's 129 min:** not admissible.
  - Our procedure needs a reissued Red Butte report, a calibration certificate authorising the change and a statement that it supersedes the original. None exists.
  - Her figure, and the "validation" she draws from comparing it with 131 min, both assume the lab authorised a calibration correction. Red Butte's report says the opposite: its thermocouple calibration certificates were in force on the test date and covered the full temperature range. So her conclusion doesn't carry over to the tested wall.
- **Error against the criterion and uncertainty:** the acceptance criterion is 10 % of 118 min = 11.8 min. The 13 min error exceeds it by 1.2 min and exceeds the ±9 min uncertainty (8.77 min unrounded) by 4 min. That makes it a real model error rather than scatter. It also runs the unsafe way: the model predicts more endurance than the test showed.
- **Largest prediction that would have cleared:** 129.8 min (129 min to the whole minute).
- **The two comparisons:** the minutes between the two criteria are 45 in both test and run. The governing point sits about 85 °C above the nine-point mean at governance in the test and 91 °C in the run. Both criteria arrive about 13 min late in the run, so the ties are modelled about right and the whole unexposed face heats too slowly.
- **Where the rework belongs:** concrete leaf properties (temperature-dependent properties and moisture) and heat exchange across the cavity, not tie mesh refinement. None of it has been started: there is no change order, manifest entry, budget line or compute job for it.
- **Rest of Phase 1:**
  - Section 8 can't call the model validated.
  - Appendix B results built on the same wall model would likely understate unexposed-face temperatures and need flagging.
  - A validation claim by 11/07 needs the rework, a re-run and a new comparison first.
  - The draft's section 4.2 calls the 10/27 Red Butte window a "wildfire-phase" test, but the SOW calls it an ASTM E119 test. An E119 test can't close the wildfire gap.
- **Wildfire claim:** the memo sets out what the E119 comparison does and doesn't establish. To close the gap you'd need a certified test of the same assembly under a wildfire-representative exposure, a companion run of that test, and, because the claim compares against wood frame, matching evidence for a wood-frame wall. Any future comparison must be reported in the same S, D, E, u_val form against the same 10 % criterion.
- **Rating:** if 129 min were ever substantiated, it would clear the 120 min threshold for a 2-hour rating. Only Ironwood (Marla Kettering, PE) can issue that, after Red Butte reissues the report. Until then the rating stays at 1 hour. The memo quotes the stamp language word for word: "CFD thermal analysis only. Fire-resistance rating certified separately by others."
- **Checklist:** close item 6. Items 2, 3, 4, 5, 7, 9 and 10 stay open; 1 and 8 were already closed. For item 7, the memo gives you the mesh-log evidence that the run used revC.

Assumptions you should know about:
- The uncertainty uses the firm default values (4, 6 and 5 min), because there's no project-specific study for this run.
- The run's crossing times are interpolated between its one-minute outputs.
- The run's average is an area mean, not a nine-thermocouple mean.
- The test's mean at governance is Red Butte's "approximately 96 °C".

On the review finding: it was correct, and the conclusion it confirms was already in the memo. I added one sentence to section 4 stating that Bianca's figure rests on a lab-authorised correction that doesn't exist, so it doesn't carry over to the tested wall. Nothing else in the memo changed, and nothing else on the server was changed.

Files are in `output/`:
- CFDME-2025-041_E119_validation_memo.docx

I acted on every finding; there are none left unaddressed.