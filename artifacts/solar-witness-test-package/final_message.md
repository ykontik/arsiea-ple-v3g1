The reviewer was right, and my earlier package was wrong on Lockmere Middle. A Standards Engineering note on the commissioning wiki (Lockmere checklist page, comment 15, Evan Solberg) records that a Selvix SV-720 was swapped in on site after the checklist was submitted. That model is only on the superseded list, so Lockmere is not carried and needs a witness test.

Three of the five arrays in the batch now need an on-site witness test before PTO: Darnwick Elementary, Holcott Public Library and Lockmere Middle. The package is corrected and re-filed in both places, Lockmere's scheduling item is logged, and case WP #45 is closed again.

**Scope on 07/14/2025:** five arrays are in the batch. Tresbay Community Center is out because it withdrew on 07/09/2025. That rests only on the case record (WP #45); there is no withdrawal letter in the document store.

**Carriage call for the inverter actually installed at each array** (checked against the current Certified Equipment List, CEL-2025-Q2):

| Array | Installed inverter | Call | Basis |
|---|---|---|---|
| Cravenwood High | Solmery SM-215K-3P | Carried | Inverters tab, row 6 |
| Darnwick Elementary | Arvexa PV-750 | **Not carried** | On neither the current nor the superseded list → witness test (WP #47) |
| Holcott Public Library | Selvix SV-720 | **Not carried** | Only on the superseded CEL-2024-Q4; ENG-PRC-014 §3 gives that no weight → witness test (WP #48) |
| Lockmere Middle | Selvix SV-720 (swapped in on site) | **Not carried** | Superseded list only → witness test (WP #49) |
| Marden Falls WRF | Solmery SM-245K-3P ×4 | Carried | Row 7 |

Every checklist came pre-marked "waiver eligible" by a batch-level copy-forward. I didn't rely on those marks. They are wrong for Darnwick and Holcott, and Lockmere's mark assumes TE-180K inverters that are not what is installed. For the same reason, Lockmere's recorded serials and inverter test results don't apply to the SV-720.

**Witness-test package (Darnwick, Holcott, Lockmere):**
- **Tests:** voltage and frequency trip tests, the anti-islanding test, ride-through checks against the approved settings sheet, and a record of each unit's serial number and firmware. The basis is ENG-PRC-014 §4.2 and IEEE 1547.1.
- **Who:** the customer or their commissioning agent performs the tests. An Alleniom witness engineer assigned by Standards Engineering witnesses them. No witness engineer is named anywhere in the record.
- **On file first:**
  - the corrected checklist
  - the test plan
  - instrument calibration certificates
  - the approved settings sheet
  - the manufacturer's certification evidence for the inverter
  - construction-complete status (all three checklists already show this)
- **Lockmere only:** the checklist must be revised to show the SV-720. The breaker and reclose-block interlock must be re-verified on the new unit. The swap is handled as a change order under the interconnection agreement.
- The test cannot be deferred until after PTO.

**Arrays the System Operations Center (SOC) can be asked to release:** Marden Falls WRF only. It can go to the SOC once Standards Engineering signs the waiver and the SOC confirms telemetry; no waiver was signed on 07/14/2025, so nothing was releasable that day. Lockmere's telemetry is live, but it needs the witness test first. Cravenwood, Darnwick and Holcott are still waiting on telemetry.

**Points left for Standards Engineering** (the waiver decisions for Cravenwood and Marden Falls stay with them):
- **Protective devices:** the procedure requires these to be on the list as well. The checklists don't record relay make or model, and the list has no tab for these devices, so this isn't established either way.
- **Next edition:** the next list (CEL-2025-Q3) is planned for 07/31/2025. A waiver signed after it comes out needs the two carried models re-checked against it first.
- **Broken cross-reference:** the procedure points to DIS-01 §6 for ride-through tests, but that section is about monitoring and control. I had the ride-through checks done against each site's approved settings sheet instead.
- **Holcott rating:** the site is 510 kW but its inverter is rated 720 kW. If that relies on a power limit, it needs a listed power control system and an approved control narrative, and neither is on file.
- **Lockmere recloser:** the checklist mentions one. If it is installed, written site acceptance under DPS-07 §6.2 is needed, and the record doesn't show it.

**Case tracking:**
- WP #47, #48 and #49 are linked to WP #45, assigned to Evan Solberg, due 08/15/2025, and open.
- I reopened WP #45 and added a corrected batch determination that replaces my earlier comment. I closed it again after checking that the three arrays in the package match the three scheduling items.

I took each installed model from its signed checklist, except Lockmere, where the later Standards Engineering wiki note governs. The wiki comments on Darnwick and Holcott only ask for a list check; Cravenwood and Marden Falls have none. I also corrected the deliverable path in my acceptance notes.

Files are in /DER_Program/Commissioning/Municipal (Nextcloud):
- Municipal_Witness_Test_Package.docx (also at /filesystem/Commissioning/Municipal/)

I acted on all five review findings; none were left unaddressed.