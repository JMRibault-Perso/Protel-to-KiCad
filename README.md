# Protel-to-KiCad

KiCad 10 importer for Protel 99SE design databases (`.DDB`) and legacy schematic files (`.Sch`).

The importer has a command-line interface, a PCB Editor action plugin, and a C++ patch that adds **Protel 99SE Project...** to KiCad's main **File → Import Non-KiCad Project** menu. It does not modify the source DDB.

Current version: **0.3.2 (testing)**. Releases follow Semantic Versioning; see [CHANGELOG.md](CHANGELOG.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

For native launcher integration and custom KiCad builds, see [NATIVE_KICAD.md](NATIVE_KICAD.md).

## Current support

- Reads Protel 99SE Jet/Access databases.
- Preserves all extractable DDB documents in their logical folder hierarchy.
- Reads Protel ASCII and binary schematic format 1.2/2.0.
- Converts symbol definitions, component placements, pins, wires, buses, bus entries, junctions, net labels, power labels, and basic symbol graphics.
- Converts Protel PCB 3.0/4.0 binary and supported ASCII boards to KiCad 10 `.kicad_pcb` files.
- Maps global Protel clearance, width, via/drill, solder-mask, annular-ring, and hole-size rules into KiCad board settings and the Default net class.
- Writes `schematic-pcb-reconciliation.json` with reference, footprint, missing-component, and mismatch checks between migrated schematics and the PCB.
- Preserves scoped Protel rules as a project text variable and maps polygon clearances/minimum thickness/thermal bridge widths into KiCad zones.
- Preserves footprints, pads, tracks, vias, nets, copper fills, graphics, and dimensions.
- Uses matching DDB Gerber keep-out data (`.GKO`) when available to reconstruct the KiCad board outline as Edge.Cuts.
- Rebuilds project-local footprint libraries from embedded PCB footprints so schematic footprint assignments use the migrated `Protel99` library.
- Mirrors the DDB folder structure for converted schematics and PCBs, and names the KiCad project after the primary root schematic so it opens directly in KiCad.
- Converts detected Protel sheet symbols into KiCad hierarchical sheet links.
- Extracts and converts embedded Protel schematic libraries to KiCad 10 `.kicad_sym` files.
- Creates a project-local `sym-lib-table` so migrated libraries are visible in Eeschema.
- Writes KiCad 10 `.kicad_sch` and `.kicad_pro` files.
- Produces a `migration-report.json` listing converted, preserved, and skipped documents.

Both Protel ASCII and binary schematic format 1.2/2.0 are now read and converted, including normal/DeMorgan alternate bodies and IEEE body data where present. Binary primitives currently cover components, pins, wires, buses, bus entries, junctions, net/power labels, text, lines, polylines, and rectangles. Pin electrical endpoints, mirrored placements, rotations, and multi-unit symbols are converted so wires attach to the original pin locations. Pin name/number sizes, visibility, electrical types, and schematic symbol colors are retained where KiCad permits. Ellipse/arc primitives carry their original stroke/fill colors and independently scaled X/Y radii (for non-circular arcs such as OR/NOR-gate tips); sub-millimeter seams can remain where the source geometry itself is not perfectly tangent. Original extracted documents remain under `original/` for audit and recovery. Hierarchical sheet symbols, sheet entries, and Protel ports are converted when target metadata is present. Embedded images and standalone PCB 3.0/4.0 binary library documents remain reference/preservation-only because no representative PCB-library stream is present in the supplied corpus. Converted schematic symbols are available through the generated project-local symbol library table. PCB conversion is best-effort; inspect board outlines, zones, and rule mappings before fabrication.## Command-line use

Python 3.10 or newer is required.

```powershell
python -m pip install .
protel-to-kicad "C:\path\Legacy Project.DDB"
```

Choose another output directory with:

```powershell
protel-to-kicad "C:\path\Legacy Project.DDB" --output "C:\path\Migrated Project"
```

Standalone ASCII or binary `.Sch` files, and standalone Protel schematic `.Lib` files, can be converted in the same way.

Without installation, run from a source checkout:

```powershell
$env:PYTHONPATH = ".\src"
python -m protel_to_kicad "C:\path\Legacy Project.DDB"
```

## Install the KiCad 10 plugin

### KiCad Plugin and Content Manager

A PCM package can be built with:

```powershell
python tools\build_pcm_package.py
```

The archive is written to `dist/`. Its metadata uses your maintainer email (`jmribault@gmail.com`) and KiCad PCM schema v2, identifier `com.github.jmribault-perso.protel-to-kicad`, and the SWIG runtime required by the current Action Plugin. Before submitting to KiCad's official metadata repository, create a tagged GitHub release, attach the ZIP, compute its SHA-256/size, and submit only the release `metadata.json` to the KiCad Package Metadata repository.

### Direct installer

Run:

```powershell
python install_plugin.py
```

The installer copies the self-contained package, including the vendored pure-Python Jet database reader, into the current user's KiCad 10 scripting plugin directory. Restart KiCad, then select **PCB Editor → Tools → External Plugins → Migrate Protel 99SE project**.

The plugin asks for a `.DDB` or `.Sch`, writes the project beside the input file, displays a summary, and can open the generated KiCad project.

A custom plugin directory can be used with:

```powershell
python install_plugin.py --plugin-root "C:\custom\plugins"
```

## Validation

Run the unit tests from the repository root:

```powershell
python -m unittest discover -s tests -v
```

Generated schematics are compatible with KiCad 10 and can be checked with:

```powershell
kicad-cli sch erc "Migrated Project\Project.kicad_sch"
```

ERC warnings are expected for intentionally unused multi-unit gates, original duplicate pin numbers, off-grid legacy geometry, and unconnected test points. Hidden VCC/GND power pins are now placed in KiCad common unit 0 and netlist export is verified for their names. Migration is necessarily best-effort for legacy files; compare the result with the original design before reuse.

## Output layout

```text
Project_kicad/
├── original/                 # Lossless extracted DDB contents
├── Project.kicad_sch         # Main converted schematic
├── Project.kicad_pro         # KiCad project
├── Previous Rev/              # Original DDB folders preserved
│   └── Rev 01/board.kicad_pcb
├── additional sheet.kicad_sch
├── board revisions.kicad_pcb
├── footprints/Protel99.pretty
├── fp-lib-table              # Project-local footprint registration
├── libraries/                # Migrated .kicad_sym symbol libraries
├── sym-lib-table             # Project-local library registration
└── migration-report.json
```

## Publishing and KiCad upstream integration

The recommended path is to publish this repository and PCM releases first, then gather field reports from legacy Protel users. Public GitHub discussions and releases let users discover the tool without changing KiCad itself.

For inclusion in KiCad's official addon repository, submit PCM metadata through KiCad's Package Metadata repository after a public release exists. For the C++ main-window import entry, file and obtain assignment on a KiCad issue before proposing the patch; KiCad does not accept unsolicited merge requests from new contributors. See [CONTRIBUTING.md](CONTRIBUTING.md).

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for bundled dependency notices.