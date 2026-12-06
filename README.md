# MIDI Pickup

**Product:** Seven-string polyphonic guitar-to-USB-MIDI with independent per-string pitch expression.  

## Current direction
The nine-sensor Hall array observes seven strings independently plus two outer reference channels. 

**Handoff requirement:** the `main` branch must always be independently handoff-ready for a new engineer. The [main-branch handoff standard](docs/main-branch-handoff-standard.md) defines the required project context, accurate status, actionable next work, and reproducible development/validation guidance. This is a continuous constraint on every merged change.

## CI validation

The repository now uses KiCAD MCP Server in unified CI workflow in .github/workflows/ci.yml; it replaces the previous collection of overlapping and historical workflows. It runs on every pull request, on pushes to main, and by manual dispatch.
