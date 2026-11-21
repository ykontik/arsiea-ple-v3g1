I've written the disposition note to `/filesystem/CFDME-2025-041_transient_solve_disposition_revA.docx`, on the letterhead and dated 10/10/2025. It rejects attempt 3 and does not authorize a fourth steady attempt. The signature lines and seal are left blank for you and Marguerite Falk to sign.

**The residual plateau**
- **What it is:** the plume's own puffing, not a numerical problem.
- **What this plume should show:** with the 3.0 m fire diameter, 0.87 Hz and a period of 1.15 s (unrounded 0.8660 Hz and 1.1547 s).
- **What the run showed:** a period of 1.15 s (0.87 Hz), in the residuals and in the temperature and vertical-velocity probe on the plume centreline.
- **How close:** within 0.41 %, which is finer than the precision the log reports to.
- **Steady solution:** none exists. Our modelling standard (§4) says no time-invariant flow field exists for a puffing plume, and §3.6 forbids steady solvers for this work. Mulshi's three proposed fixes for a fourth attempt are rejected.
- **Log error:** the log gives the period as "~1150 iterations", but the run stopped at iteration 800. I used only the 1.15 s figure.

**The rest of the delivered setup**
- The case was built by copying the Dry Wash high-altitude aerodynamics case, which our standard prohibits. That case's validation does not carry over, and the physics must be rebuilt.
- The note tabulates 12 items against the standard, with what each should be. The main ones:
  - replace the steady k-epsilon model with LES (WALE preferred);
  - add the multi-region wall model (both leaves, the cavity and each tie);
  - set the radiation to our reference table (4 directions, 2 bands split at 2.5 µm);
  - delete the Dry Wash freestream values;
  - check the fire source delivers the design 30.1 MW (0.674 kg/s of the heptane stand-in fuel); the delivered files don't show this.
- Mulshi's own records disagree: their case export, the run log and the live control file each describe a different setup.

**The run you're authorizing (case 3.1-B, 240° at 8 m/s)**
- The block is our reference dictionary with two entries changed: `endTime 31.10 s` and `writeInterval 0.0461 s`. The rest stays as in the reference: `adjustTimeStep yes`, `maxCo 0.9`, `maxDeltaT 0.01 s`, `writeControl adjustableRunTime`, and a starting `deltaT` of 0.001 s.
- 31.10 s is about 8.00 s of startup plus 20 periods (23.09 s), rounded up. If the startup hasn't cleared by 8.00 s on this mesh, extend `endTime` by the shortfall.
- 0.0461 s gives 25.05 samples per period; 0.0462 s would give 24.99, below the 25 required.
- Nine entries differ from Mulshi's block. The note lists both values for each; the main ones are `endTime` 2000 vs 31.10 s, a fixed vs adaptive time step, and `writeInterval` 100 steps vs 0.0461 s.

**Mesh and verification**
- Attempt 3 ran on our production mesh (11,214,862 cells, geometry revC), not on the study's fine grid (11,196,000 cells).
- The study's resolution "PASS" does not carry over as acceptance of the production mesh. Only the plume-resolution ratio carries over (7.52, within the 5–10 band), because both meshes use 0.5 m cells in the plume core.
- The study's 84 % resolved-turbulence figure has to be shown again on the production mesh.
- Not covered by our verification:
  - the wall, cavity and tie regions;
  - the lower domain top (40 m against 60 m in the study);
  - the averaging window behind the 84 % figure. Either the study run's averaging record or a calculation on the authorized run over at least 11.55 s (10 puffing cycles) after startup would settle it;
  - geometry revD, which arrived after the mesh was built and needs a change order first.

**What carries forward**
- The revC geometry, the production mesh, the probe locations, and the solver, combustion and radiation model choices (their settings are rebuilt).
- The inlet type, with reference speed 8.0 m/s at reference height 6.1 m (20 ft) and zero displacement height.
- The roughness length of 0.03 m has no source in the site weather data, so it needs a documented basis.
- The flow direction (−0.5000, −0.8660, 0) is wrong. It treats 240° as a math angle; wind from 240° needs (0.8660, 0.5000, 0) in an east–north frame.

**Cost (solver wall clock only)**
- **Per case:** 4 h 28 min.
- **Full matrix:** 26 h 49 min for the six cases in the SOW.
- **Rate used:** the study's fine-grid run, 40 s simulated in 5 h 45 min.
- **Can Falk's basis be met?** No, on three of her conditions:
  - The rate isn't from the production grid, and that mesh hasn't had a transient run.
  - The mesh and the solver setup both differ from the study run.
  - The study run's core count isn't recorded. The October scheduler accounting for that job, or the authorized run's own core count, would settle it.
- **Time step and Courant margin:** the study's time step (mean 2.2 × 10⁻³ s) was held at the Courant limit, with a maximum of 0.90 against 0.9, so there was no margin. The production mesh has cells half the size of the study's smallest, so its step may be up to half as long.
- **What the figure is worth:** an internal planning floor, likely low; don't quote it to the client. Re-project from the authorized run's own rate once its startup clears.
- **What attempt 3 consumed:** 6 h 41 min on 64 cores, 424.3 CPU-hours. That is 2 h 13 min more than one authorized case, or 1.49 times. The last 25 iterations took about 1 h 21 min longer than normal, which the log doesn't explain.
- **Usable downstream:** none of its solution fields, and it gives no cost rate. It only confirms the mesh runs on 64 cores at 3.14 GiB per core, and it backs up the expected puffing period.

**Assumptions to check**
- I listed you as the preparer and stamp holder (Gordon Selby, PE #48213) and Marguerite Falk as reviewer.
- The 8.00 s startup comes from the study and the Phase 1 report, not from this mesh.
- The flow-direction fix assumes the mesh x-axis points east and y-axis north.
- Section 3.5 of our standard requires temperature-dependent solid properties, but its Appendix A says constant. I applied §3.5 and referred the conflict to Falk.

**Review findings**
- Finding 1 (no steady solution exists): already stated in Section 2; no change.
- Finding 2 (verification ran on the study grid, not the production mesh): already in the note; I added an explicit sentence that the study's pass does not carry over to the production mesh.
- Finding 3 (Dry Wash parent is a different regime): already stated in the setup review (Section 3); no change.
- Finding 4 (cost rate from a different grid): already stated in the cost section; no change.
- Finding 5 (averaging window not recorded): already named; I added what would establish it.
- Finding 6 (core count not recorded): already named; I added what would establish it.