# KiCad authoring checkpoint

This directory is the editable source of truth for the five-sheet MIDI pickup schematic project.
It was authored through the pinned KiCad MCP Server v2.10.0.

## Preservation policy

- Existing schematic and project files are preserved across CI runs.
- MCP edits are applied incrementally to the checked-in checkpoint.
- A full clean rebuild is permitted only when MCP_REBUILD_CIRCUIT=1 is explicitly set.
- The MCP checkpoint marker is committed with the project so a failed validation never causes the next run to discard its work.

## Known layout correction

- C40 retains its value property (10uF +5V_SENSOR bulk) for project/BOM use, but the long displayed Value field is hidden to avoid the USB_DM label and capacitor-body collision.

## Review status

A clean ERC and legibility check are necessary, not sufficient. Render and visually review all five sheets before treating the schematic layout as approved.

