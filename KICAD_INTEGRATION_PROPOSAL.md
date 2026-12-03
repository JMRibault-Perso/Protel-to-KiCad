# KiCad integration proposal

This document is the issue draft for requesting acceptance of native KiCad main-window integration. Submit it only after reading KiCad's current code contribution policy and obtaining maintainer guidance/assignment.

## Proposed title

Add Protel 99SE DDB import entry to the KiCad project manager

## Problem statement

KiCad 10 has native imports for Altium, CADSTAR, EAGLE, EasyEDA, gEDA/Lepton, PADS, P-CAD, and other formats, but has no importer for legacy Protel 99SE design databases (`.DDB`) or their binary V4-era schematic, PCB, and library streams. Protel 99SE projects are still encountered in maintenance, reverse engineering, and long-lived industrial designs.

A standalone open-source importer exists at:

https://github.com/JMRibault-Perso/Protel-to-KiCad

It currently provides a KiCad 10 Action Plugin, CLI, and PCM package. The importer converts ASCII/binary schematics, PCB 3.0/4.0 boards, schematic symbols, embedded footprints, hierarchy metadata, and selected PCB rules. Original DDB content is preserved and migration reports identify reconciliation problems.

## Proposed UX

Add an entry to the KiCad main project manager:

**File → Import Non-KiCad Project → Protel 99SE Project...**

The patch in `patches/kicad-10-protel-import-menu.patch` demonstrates the UI integration. It selects a DDB/Sch/Pcb/Lib input, asks for an output folder, invokes the converter, and opens the generated `.kicad_pro` project.

## Integration choices for discussion

1. **Thin external-converter bridge (lowest risk)**
   - Native C++ menu/dialog integration.
   - Converter runs as an external process.
   - No new proprietary/binary parser dependency is added to KiCad.

2. **PCM plugin integration only**
   - No main-source changes.
   - Users invoke the importer from PCB Editor → Tools → External Plugins.
   - This is available immediately through a private/public PCM repository.

3. **Future in-process SCH_IO/PCB_IO importer**
   - Requires a separately reviewed parser architecture and licensing review.
   - Larger maintenance burden; likely unsuitable until the external importer has meaningful field validation.

## Why this should be accepted only after discussion

- The converter remains best-effort for very old proprietary formats.
- A standalone Python package is easier to iterate than a KiCad-maintained binary importer.
- KiCad's contribution policy requires lead developer assignment before a merge request.
- The C++ patch is a prototype against KiCad 10 and must be rebased/reviewed by KiCad maintainers.

## Acceptance questions

- Is a Protel 99SE importer in scope for KiCad, or should it remain external/PCM-only?
- If in scope, should the first integration be an external-converter bridge or a native IO plugin?
- Which maintainer/team owns the project-manager UI and import workflow review?
- What compatibility and support policy is expected for legacy V4 Jet/DDB records?
- Should Protel ASCII files be routed through existing Altium/P-CAD-style import infrastructure?

## Validation supplied with the proposal

- Unit tests for DDB, binary schematic, symbol library, and PCB conversion.
- KiCad 10 CLI validation for schematic, symbol, footprint, and PCB outputs.
- Representative USB project: 5 schematics, 7 PCB revisions, 3 symbol libraries, 21 embedded footprints.
- Schematic/PCB reconciliation report and Gerber-derived board-outline comparison.
- Known limitations documented in README and CHANGELOG.

## References

- KiCad code contribution policy: https://dev-docs.kicad.org/en/rules-guidelines/code-contribution/
- KiCad code style: https://dev-docs.kicad.org/en/rules-guidelines/code-style/
- KiCad addon publishing: https://dev-docs.kicad.org/en/addons/
- Project repository: https://github.com/JMRibault-Perso/Protel-to-KiCad
