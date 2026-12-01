> **OBSOLETE — HISTORICAL REFERENCE ONLY (2026-12-01).** This revision/design is retired and is not an active specification or implementation baseline. Preserve for provenance only; do not continue its hardware, PCB, footprint, mechanical, connector, or component decisions. The active authority is [the Synthetic Circuit and Oscillator Validation Roadmap](../synthetic-validation-roadmap.md) (adjust relative path as appropriate), with the current logical circuit contract at `hardware/schematics/synthetic-circuit-contract.md`. All parameters reused from this document must be re-derived and revalidated. Physical design is explicitly deferred.

---

# Hall Rev A pre-Nu Multi compatibility baseline

**Baseline date:** 2026-11-30  
**Baseline commit:** `a6e7b510835b8fa5cc2430f014f11f00c6e1a060`  
**Baseline branch:** `baseline/hall-rev-a-pre-nu-multi-2026-11-30`  
**Baseline state:** the `main` branch at the commit above, before any Nu Multi compatibility changes.

This is the rollback/reference point for the Nu Multi 7 compatibility investigation. Compare later work against this commit, not against a moving branch name:

```sh
git diff a6e7b510835b8fa5cc2430f014f11f00c6e1a060..HEAD
git switch --detach a6e7b510835b8fa5cc2430f014f11f00c6e1a060
```

The baseline contains the existing seven-channel DRV5055A2 Hall pickup design, ADS131M08 acquisition architecture, Rev A controller schematic/placement, channel-8 calibration/witness circuit, Teensy 4.0 firmware and deterministic pitch benchmark foundation. It is not a fabrication release: the controller PCB remains unrouted and physical acquisition/pickup validation remain open.

**Change isolation rule:** Nu Multi work is additive. Do not modify the Hall sensor topology, Hall-specific analog front end, Hall PCB layout, native profile defaults, or existing Hall benchmark fixtures as part of compatibility work. Any shared abstraction must preserve the baseline Hall behavior and prove that with regression tests.

**Git tag note:** the GitHub integration used for this change can create branches and commits but does not expose Git tag creation. The immutable commit SHA and dedicated baseline branch above preserve the exact baseline; a lightweight/annotated Git tag should still be created when tag-write access is available, using a name such as `hall-rev-a-pre-nu-multi-2026-11-30`.
