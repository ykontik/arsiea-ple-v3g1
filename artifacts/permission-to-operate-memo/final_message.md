I've drafted the memo to Lena and opened the work package. The answer to her is **hold: Permission to Operate cannot issue on 08/04/2025 on the record as it stands at 07/14/2025.**

All three review findings agree with what the memo already said. I added two sentences to make them explicit: Item B now states that the 07/08 telemetry confirmation does not carry over to a PTO on 08/04. Item D now names what would settle the RTU's power draw: either a site-specific RTU installation drawing listing the loads in the RTU enclosure, or a measured enclosure load followed by a UPS discharge test. I regenerated the memo and reopened it to confirm both sentences are in it. The earlier fix to the acceptance notes stands: the work package isn't a file, so the notes now list only the memo as a file.

**What stands in the way**
- **The RTU has no power before PTO (main defect).** The utility RTU's station service comes from the PV switchboard through the customer's auxiliary transformer and panel. That is on the customer's side of the POI recloser. Under the ISA (§6.1) the recloser stays open until PTO, and it has been open since 15:35 on 07/08/2025. Taking the customer's own 5.5 h UPS figure, the RTU has been dark since about 21:05 that evening. Two requirements therefore can't be met: live telemetry at the moment PTO issues (TCS-02 §5; ISA §6.2 and §7.2), and a first parallel operation with the recloser under active SCADA supervision (DPS-07 §6.3; ISA §6.3).
- **Lena's own 07/08 telemetry confirmation doesn't carry over.** It was given while the recloser was closed for the witness test, and before Corwyn's PTO request of 07/10. It has to be redone at the moment of issue.
- **The per-inverter readings can't be valid while the site is off.** The inverters only power up from the grid side, so their readings fail at SCADA until the site is energized. Corwyn's ISA, unlike Halbray's, has no term allowing the site to be energized before PTO. Marcus Deele (SCADA/EMS Engineering) has to decide how to handle this. If it takes energizing the site with the inverters held from exporting, Contracts and Corwyn need to sign an ISA §12.1 amendment.
- **The UPS's 4-hour ride-through isn't established.** No document about the Corwyn site gives the RTU's power draw. My calculation from the UPS data sheet: 5.5 h implies about 25 W. At a 50 W draw (Prairie Corridor's RTU and modem, used only as an example) the UPS gives 3.88 h new and 3.1 h after the data sheet's 20% derate, below the 4 h TCS-02 §3.4 requires.

**Who has to act, and can it be done by 08/04?**
- Corwyn and Brantley Electric re-feed the RTU circuit from a supply that stays live with the recloser open; the office building panel LP-2 is the obvious one. They also show the UPS is big enough. The City of Wrenford permits and inspects the new circuit.
- SCADA/EMS Engineering records the arrangement and the RTU's power draw, and decides the inverter-readings method.
- The SOC confirms live telemetry at the moment of issue.
- The work is small and could physically be done in the 15 business days, but nothing on the record shows any of it started. The memo gives my planning dates (07/18 to 08/04), and PTO moves with any step that slips.

**Found in order:** the executed ISA, the witness test (every reading inside its limit), the inverter listing and certificate (serial numbers match), the Wrenford final approval and the revenue meter. A spot check of the customer's electrical design found nothing else. The four matters under separate review are listed in the memo as not addressed.

**Assumptions to check before signing:**
- No Corwyn site-specific RTU drawing is on the record, so the RTU's supply route comes from the contractor's Rev C schedules. If the RTU actually has another supply that stays live with the recloser open, the RTU-power and UPS findings fall away; the inverter-readings finding remains.
- The Corwyn schedule doesn't name the UPS make; I used the Corvane OL-1500R data sheet, which matches the stated 1.5 kVA online UPS.

The memo has a blank signature block for the reviewing engineer. It also notes, as not affecting PTO, a wrong cross-reference in the witness-test procedure for Standards Engineering to correct.

**Work package:** #47 in DER Program Backlog Review, assigned to S. Rennick (Commissioning), high priority, due 08/04/2025. It records the hold and the basis, with each action, its owner and planning date, including what Corwyn Realty Partners has to settle.

File is in /filesystem:
- Corwyn_PTO_Memo.docx

Findings not acted on: none. All three were correct, and each was already reflected in the memo.