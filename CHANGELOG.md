# Changelog

All notable changes to this project are documented here. The project follows [Semantic Versioning](https://semver.org/): incompatible importer behavior or data contracts increment the major version, feature additions increment the minor version, and compatible fixes increment the patch version.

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
