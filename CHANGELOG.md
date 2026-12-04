# Changelog

All notable changes to this project are documented here. The project follows [Semantic Versioning](https://semver.org/): incompatible importer behavior or data contracts increment the major version, feature additions increment the minor version, and compatible fixes increment the patch version.

## 0.3.2 — 2026-12-03

### Fixed

- `KicadString` (the Protel-to-KiCad overline converter, shared by the schematic and PCB net-name parsers) now groups consecutive overlined characters into a single `~{...}` run. Previously each character got its own `~{X}` block, which rendered as a series of short, gapped overbar segments (e.g. `~{M}~{E}~{M}~{A}~{C}~{C}`) instead of one continuous bar across the whole signal name (e.g. `~{MEMACC}`).

## 0.3.1 — 2026-12-03

### Fixed

- Protel's per-character backslash overline notation (e.g. `I\O\R\`) is now converted to KiCad's `~{...}` overbar markup for pin names, net labels, power objects, ports, and graphic text in both the ASCII and binary schematic parsers, instead of being emitted as literal backslashes.
- The ASCII schematic parser now tracks the Normal/DeMorgan/IEEE sections of each symbol unit correctly. Previously, graphics and pins following `EndNormalPart`/`EndDeMorganPart` were misread as header text, which could both drop the DeMorgan/IEEE alternate body and, when the stray text was the last non-empty header line, corrupt the detected symbol name—causing unrelated components to collide under the same synthesized library name and appear with mismatched pins/graphics.
- `Polygon` and `EllipticalArc` primitives are now recognized in the ASCII schematic parser (previously silently dropped), and `Arc`/`Ellipse`/`Polyline` now carry their original stroke/fill colors instead of falling back to KiCad's default outline color.
- Fixed an arc/ellipse radius unit mismatch in the ASCII parser that produced oversized, disconnected curves instead of ones meeting their adjoining straight edges.
- Fixed non-circular arcs (e.g. the OR/NOR-gate output tip, where the X and Y radii differ) collapsing to a single `min(rx, ry)` radius for both axes, which distorted the curve and left a visible gap between it and the straight lines it should touch.
- Fixed a `Rectangle` fill-color flag that checked the wrong field, and ellipse/arc graphics in the binary parser now also carry their original stroke/fill colors.

## 0.3.0 — 2026-12-02

### Added

- KiCad 10 PCM package metadata and reproducible archive builder.
- Protel ASCII and binary schematic 1.2/2.0 conversion.
- Multi-unit symbols, hidden common power pins, and DeMorgan/IEEE alternate bodies.
- DDB extraction with original folder hierarchy preservation.
- Schematic symbol-library and project-local footprint-library generation.
- PCB 3.0/4.0 board conversion, including pads, tracks, vias, fills, dimensions, rules, pours, and Gerber-derived outlines.
- Hierarchical sheet links and sheet entries when Protel target metadata is present.
- Schematic-to-PCB reconciliation and migration reports.
- Main KiCad window import patch for custom KiCad 10 builds.

### Known limitations

- Standalone PCB 3.0/4.0 binary library documents require a representative input file before safe implementation.
- Embedded or linked image support depends on original referenced files remaining available.
- Annotated schematic errors, unused units, and legacy duplicate pin numbers may remain where present in the Protel source.
