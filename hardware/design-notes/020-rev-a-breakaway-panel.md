# 020 — Rev A breakaway panel

## Purpose

This note records the first integrated Rev A manufacturing-panel placement that joins the nine-sensor ADS9308 bridge, the retained controller electronics, and sacrificial handling material in one temporary panel. It supersedes the separate-board placement-only presentation for panel geometry, but does not claim a routed or fabrication-approved design.

## Panel geometry

| Feature | Dimension / position |
|---|---:|
| Overall panel | 95.55 × 91.55 mm |
| Sensor/ADC bridge | 95.55 × 20.00 mm |
| Controller daughterboard | 89.55 × 64.55 mm |
| Controller origin in panel | X=3.00 mm, Y=24.00 mm |
| Bridge origin in panel | X=0.00 mm, Y=0.00 mm |

The bridge's 95.55 mm dimension is the panel's longest axis. The accepted nine Hall sensor centers and 10.2 mm pitch are not changed. The controller is a separate daughterboard below the bridge. The unused left, right, and bottom strips are sacrificial handling rails.

## Breakaway tabs

Mouse-bite perforations use 0.50 mm NPTH holes on 0.80 mm pitch, three holes per tab (30 holes total). Tabs are mechanical only.

- Bridge-to-controller: three tabs centered at X=16.00, 47.775, and 79.55 mm across the 4.00 mm inter-board gap.
- Controller-to-left/right rails: two tabs per side centered at Y=43.00 and 68.00 mm.
- Controller-to-bottom rail: three tabs centered at X=24.00, 47.775, and 71.55 mm.

The 16-pin J2 connector is the electrical interface between bridge and controller. Do not treat mouse-bite tabs as electrical connections.

## CAD layer convention

- `Edge.Cuts` contains the single closed 95.55 × 91.55 mm panel perimeter.
- `Dwgs.User` contains the internal daughterboard routing guides, interrupted at each mouse-bite tab.
- NPTH mouse-bite holes are placed at each tab centerline.
- Controller reference designators are retained on fabrication layers for this placement study; value text is hidden to avoid false silkscreen collisions while the controller is repacked.

Before fabrication, CAM must map the `Dwgs.User` internal guides to profile milling, preserve the tabs, and verify that the 0.50 mm holes and residual tab webs meet the selected board house's process limits. Do not send only the outer Edge.Cuts contour to a board house and expect two separated boards.

## Controller migration

The combined panel removes the obsolete ADS131M08 U1, old Hall-array connector J1, and legacy seven-string analog-conditioning groups C100–C131 and R100–R132. It retains the Teensy interface, power, TRRS witness path, ESD, source selection, VCM, calibration, and UI circuitry. Controller Teensy headers J2/J3 are renamed J8/J9 in the combined panel so bridge connector J2 retains the Design Note 019 pinout.

The generated controller placement is a compact packing pass, not a finished functional placement. Review functional grouping, connector accessibility, thermal/power constraints, clearances, and routing before release. No traces are claimed.

## Validation and release boundary

KiCad 9 CI generates `rev-a.kicad_pcb`, exports top/bottom renders, and runs standalone DRC. The generator and report are deterministic inputs to review. The design remains a placement study until the controller and bridge schematics are reconciled to the combined PCB, the internal route guides are confirmed by CAM, the DRC findings are resolved, and the ADS9308V8I lifecycle/orderability status is confirmed with TI.

Physical validation still required: panel tab breakoff quality, board-house minimum tab/web requirements, mounting-hole and cavity clearances, magnetic coupling, and acquisition timing on the final routed hardware.