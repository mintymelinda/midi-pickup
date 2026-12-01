> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This revision/design is retired and is not an active specification or implementation baseline. Preserve for provenance only; do not continue its hardware, PCB, footprint, mechanical, connector, or component decisions. The active authority is [the Synthetic Circuit and Oscillator Validation Roadmap](../../docs/synthetic-validation-roadmap.md) (adjust relative path as appropriate), with the current logical circuit contract at `hardware/schematics/synthetic-circuit-contract.md`. All parameters reused from this document must be re-derived and revalidated. Physical design is explicitly deferred.

---

# Rev A pickup mechanical reference

This directory starts the mechanical workstream under the [integrated master-assembly roadmap](../../docs/rev-a-integrated-master-assembly-roadmap.md).

## What is modelled

- `rev-a-pickup-reference.json` records the fixed nine-sensor contract and two manufacturer pickup reference profiles.
- `pickup_envelope.py` reports the geometry relationships and generates `rev-a-pickup-reference.scad`, an OpenSCAD view showing the nine Hall package envelopes against one representative seven-string humbucker body and mounting-hole centreline.
- `rev-a-pickup-reference.svg` is a generated top-view comparison of the same reference geometry.

The model is intentionally **reference-only**. It is not a PCB outline, mounting-hole drill drawing, pickup cavity model, or fabrication output. The 3.2 × 2.4 mm Hall rectangles are the current KiCad footprint's F.Fab envelope, not a verified physical keepout for every assembly condition.

## Reference findings

The DiMarzio seven-string drawing gives a 10.21 mm pole-piece pitch and 61.26 mm first-to-seventh pole span. The project requirement of 10.2 mm pitch gives 61.2 mm across the seven string sensors, a 0.06 mm span difference. The same drawing gives 89.76 mm mounting-hole centres, 95.55 mm overall mounting span, and a 78.79 × 36.58 mm pickup body envelope. Fishman's 2025 Modern Humbucker 7 tabbed drawing gives 89.00 mm hole centres and 95.50 mm overall span, demonstrating that mount geometry varies by product.

With the nine-sensor array centred, its outer sensor centres sit 1.405 mm beyond the DiMarzio body edge. Their package envelope extends farther into the mounting-tab region. This is a **mechanical fit item to review**, not a pass/fail conclusion: the actual mount ears, cavity, pickup slant, screw hardware, Hall orientation and sensor supports must be modelled together.

The former 95.55 × 20 mm strip and 89.5 mm hole pitch are retained as historical references only. The 20 mm depth is not used as a target dimension. Target cavity, mounting, height, cable and component-stack dimensions remain null until measured or tied to a specific verified instrument drawing.

## Regenerate and test

From this directory:

```sh
python pickup_envelope.py
openscad -o /tmp/rev-a-pickup-reference.stl rev-a-pickup-reference.scad
python -m unittest -v
```

To enforce the target-measurement gate:

```sh
python pickup_envelope.py --require-target
```

That command is expected to exit with status 2 until the actual instrument measurements are entered. It must not silently substitute a manufacturer pickup outline for a cavity measurement.

## Sources

- [DiMarzio 7 String Humbucker dimensions (drawing dated 2015-08-24)](https://d2emr0qhzqfj88.cloudfront.net/s3fs-public/diagrams/7_String_Pickup_Dimensions_4.pdf)
- [Fishman Fluence Electric Guitar Pickup Dimensions (2025-01), Modern Humbucker 7 String Tabbed](https://fishman.com/wp-content/uploads/2025/01/Fluence_Electric_Guitar_Pickup_Dimensions.pdf)

Manufacturer pickup drawings are evidence for those pickup products, not universal guitar cavity dimensions.