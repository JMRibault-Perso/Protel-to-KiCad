from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .ddb import extract_ddb, read_ddb
from .binary import BINARY_LIBRARY_HEADER, parse_binary_library
from .kicad import (
    write_footprint_table,
    write_project,
    write_schematic,
    write_symbol_library,
    write_symbol_table,
)
from .pcb import (
    PcbParseError,
    convert_pcb,
    export_footprint_library,
    extract_design_rules,
    extract_footprint_assignments,
)
from .sch import BINARY_HEADER, SchematicParseError, SymbolDefinition, parse_ascii_schematic, parse_schematic


@dataclass(frozen=True)
class ConvertedSchematic:
    source: str
    output: str


@dataclass(frozen=True)
class ConvertedLibrary:
    source: str
    output: str
    name: str
    symbols: int


@dataclass(frozen=True)
class ConvertedPcb:
    source: str
    output: str
    footprints: int
    tracks: int
    vias: int
    nets: int
    outline_segments: int = 0


@dataclass
class ConversionResult:
    source: Path
    output_dir: Path
    project_file: Path | None
    converted: list[ConvertedSchematic]
    converted_libraries: list[ConvertedLibrary]
    converted_pcbs: list[ConvertedPcb]
    skipped: list[str]
    warnings: list[str]


def _parse_protel_netlist(data: bytes) -> dict[tuple[str, str], str]:
    text = data.decode("cp1252", errors="replace")
    result: dict[tuple[str, str], str] = {}
    blocks = re.findall(
        r"\{I .*? ([A-Za-z][A-Za-z0-9_]*?)\r?\n\s*\{CN\r?\n(.*?)\s*\}\r?\n\s*\}",
        text,
        re.S,
    )
    for reference, pins in blocks:
        for pin, net in re.findall(r"^\s*(\S+)\s+(.+?)\s*$", pins, re.M):
            net_name = net.strip()
            if net_name:
                result[(reference, pin)] = net_name
    return result


def _unique_output(parent: Path, stem: str, suffix: str) -> Path:
    output = parent / f"{stem}{suffix}"
    number = 2
    while output.exists():
        output = parent / f"{stem}_{number}{suffix}"
        number += 1
    return output


def _document_output(destination: Path, document, suffix: str) -> Path:
    parent = destination / document.path.parent
    parent.mkdir(parents=True, exist_ok=True)
    return _unique_output(parent, _filename(Path(document.name).stem), suffix)


def _filename(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip(" .")
    return value or "schematic"


def convert_file(source: Path | str, output_dir: Path | str | None = None) -> ConversionResult:
    source_path = Path(source).resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"Input file not found: {source_path}")
    project_name = _filename(source_path.stem)
    destination = Path(output_dir).resolve() if output_dir else source_path.parent / f"{project_name}_kicad"
    destination.mkdir(parents=True, exist_ok=True)
    project_file = destination / f"{project_name}.kicad_pro"

    converted: list[ConvertedSchematic] = []
    converted_libraries: list[ConvertedLibrary] = []
    converted_pcbs: list[ConvertedPcb] = []
    skipped: list[str] = []
    warnings: list[str] = []
    design_rules: dict[str, object] = {}
    schematic_references: dict[str, str] = {}
    board_references: dict[str, str] = {}

    if source_path.suffix.lower() == ".ddb":
        contents = read_ddb(source_path)
        original_dir = destination / "original"
        extract_ddb(contents, original_dir)
        warnings.extend(contents.warnings)
        pin_netlists = {
            Path(document.name).stem.casefold(): _parse_protel_netlist(document.data)
            for document in contents.documents
            if document.name.lower().endswith(".net") and document.data
        }
        library_entries: list[tuple[str, Path]] = []
        library_dir = destination / "libraries"
        library_documents = [
            doc for doc in contents.documents
            if doc.editor.lower() in {"schlib", "schematiclib"}
        ]
        for document in library_documents:
            try:
                library_name, definitions = parse_binary_library(document.data, document.path)
                if not definitions:
                    warnings.append(f"{document.path}: schematic library is empty")
                    continue
                safe_library_name = _filename(Path(document.name).stem or library_name)
                output = library_dir / f"{safe_library_name}.kicad_sym"
                number = 2
                while output.exists():
                    output = library_dir / f"{safe_library_name}_{number}.kicad_sym"
                    number += 1
                write_symbol_library(definitions, output)
                table_name = _filename(library_name or safe_library_name)
                existing_names = {name for name, _path in library_entries}
                base_table_name = table_name
                table_number = 2
                while table_name in existing_names:
                    table_name = f"{base_table_name}_{table_number}"
                    table_number += 1
                library_entries.append((table_name, output))
                converted_libraries.append(
                    ConvertedLibrary(
                        str(document.path),
                        str(output.relative_to(destination)),
                        library_name,
                        len(definitions),
                    )
                )
            except SchematicParseError as exc:
                skipped.append(f"{document.path}: schematic library parse failed: {exc}")
        embedded_definitions: dict[str, SymbolDefinition] = {}

        footprint_dir = destination / "footprints" / "Protel99.pretty"
        pcb_documents = [doc for doc in contents.documents if doc.editor.lower() == "pcb"]
        outline_documents = [doc for doc in contents.documents if doc.extension == ".gko"]
        for document in pcb_documents:
            relative = document.path
            base_name = _filename(Path(document.name).stem)
            output = _document_output(destination, document, ".kicad_pcb")
            try:
                outline = next(
                    (
                        candidate.data for candidate in reversed(outline_documents)
                        if Path(candidate.name).stem.casefold() == Path(document.name).stem.casefold()
                    ),
                    None,
                )
                stats = convert_pcb(document.data, original_dir / relative, output, base_name, outline)
                if document.path.parent == Path(".") and document.path.suffix.lower() == ".pcb":
                    design_rules = extract_design_rules(document.data, document.path, project_name)
                    board_references = extract_footprint_assignments(document.data, document.path, project_name)
                export_footprint_library(output, footprint_dir)
                converted_pcbs.append(
                    ConvertedPcb(
                        str(relative),
                        str(output.relative_to(destination)),
                        stats["footprints"],
                        stats["tracks"],
                        stats["vias"],
                        stats["nets"],
                        stats["outline_segments"],
                    )
                )
            except PcbParseError as exc:
                skipped.append(f"{relative}: {exc}")
        if footprint_dir.is_dir():
            write_footprint_table(footprint_dir, destination / "fp-lib-table")

        candidates = [doc for doc in contents.documents if doc.editor.lower() in {"sch", "schdoc", "schematic"}]
        for document in candidates:
            if document.data.startswith(b"Protel for Windows - Schematic Capture Ascii"):
                relative = document.path
                extracted = original_dir / relative
                output = _document_output(destination, document, ".kicad_sch")
                try:
                    model = parse_ascii_schematic(document.data, extracted)
                    embedded_definitions.update(model.definitions)
                    schematic_references.update({placement.reference: placement.footprint for placement in model.placements if placement.reference})
                    model.explicit_pin_nets = pin_netlists.get(Path(document.name).stem.casefold(), {})
                    write_schematic(model, output, project_name)
                    converted.append(ConvertedSchematic(str(relative), str(output.relative_to(destination))))
                except SchematicParseError as exc:
                    skipped.append(f"{relative}: {exc}")
            elif document.data.startswith(BINARY_HEADER):
                relative = document.path
                extracted = original_dir / relative
                output = _document_output(destination, document, ".kicad_sch")
                try:
                    model = parse_schematic(extracted)
                    embedded_definitions.update(model.definitions)
                    schematic_references.update({placement.reference: placement.footprint for placement in model.placements if placement.reference})
                    model.explicit_pin_nets = pin_netlists.get(Path(document.name).stem.casefold(), {})
                    write_schematic(model, output, project_name)
                    converted.append(ConvertedSchematic(str(relative), str(output.relative_to(destination))))
                    warnings.extend(f"{relative}: {warning}" for warning in model.warnings)
                except SchematicParseError as exc:
                    skipped.append(f"{relative}: binary schematic parse failed: {exc}")
            else:
                skipped.append(f"{document.path}: unrecognized schematic payload")
        if embedded_definitions:
            embedded_library = library_dir / "Protel99.kicad_sym"
            write_symbol_library(list(embedded_definitions.values()), embedded_library)
            library_entries.append(("Protel99", embedded_library))
        if library_entries:
            write_symbol_table(library_entries, destination / "sym-lib-table")
    elif source_path.suffix.lower() in {".sch", ".schdoc"}:
        model = parse_schematic(source_path)
        output = destination / f"{project_name}.kicad_sch"
        write_schematic(model, output, project_name)
        converted.append(ConvertedSchematic(source_path.name, output.name))
    elif source_path.suffix.lower() == ".pcb":
        output = destination / f"{project_name}.kicad_pcb"
        stats = convert_pcb(source_path.read_bytes(), source_path, output, project_name)
        design_rules = extract_design_rules(source_path.read_bytes(), source_path, project_name)
        footprint_dir = destination / "footprints" / "Protel99.pretty"
        export_footprint_library(output, footprint_dir)
        write_footprint_table(footprint_dir, destination / "fp-lib-table")
        converted_pcbs.append(
            ConvertedPcb(
                source_path.name,
                output.name,
                stats["footprints"],
                stats["tracks"],
                stats["vias"],
                stats["nets"],
                stats["outline_segments"],
            )
        )
    elif source_path.suffix.lower() in {".lib", ".slb"} or source_path.read_bytes()[1:].startswith(BINARY_LIBRARY_HEADER):
        library_name, definitions = parse_binary_library(source_path.read_bytes(), source_path)
        library_output = destination / "libraries" / f"{project_name}.kicad_sym"
        write_symbol_library(definitions, library_output)
        write_symbol_table([(library_name, library_output)], destination / "sym-lib-table")
        converted_libraries.append(
            ConvertedLibrary(source_path.name, str(library_output.relative_to(destination)), library_name, len(definitions))
        )
    else:
        raise ValueError("Supported inputs are .DDB, .Sch, .Pcb, and Protel schematic .Lib files")

    if converted or converted_libraries or converted_pcbs:
        root_sheets = [
            destination / item.output
            for item in converted
            if Path(item.output).parent == Path(".")
        ]
        if root_sheets:
            preferred = next((path for path in root_sheets if path.stem == project_name), root_sheets[-1])
            project_file = preferred.with_suffix(".kicad_pro")
        write_project(project_file, design_rules)
    result = ConversionResult(
        source=source_path,
        output_dir=destination,
        project_file=project_file if converted or converted_libraries or converted_pcbs else None,
        converted=converted,
        converted_libraries=converted_libraries,
        converted_pcbs=converted_pcbs,
        skipped=skipped,
        warnings=warnings,
    )
    report = {
        "source": str(result.source),
        "output_dir": str(result.output_dir),
        "project_file": str(result.project_file) if result.project_file else None,
        "converted": [asdict(item) for item in result.converted],
        "converted_libraries": [asdict(item) for item in result.converted_libraries],
        "converted_pcbs": [asdict(item) for item in result.converted_pcbs],
        "skipped": result.skipped,
        "warnings": result.warnings,
    }
    (destination / "migration-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    common_references = sorted(set(schematic_references) & set(board_references))
    reconciliation = {
        "strategy": "reference-designator-and-footprint parity; Protel unique IDs were not exposed by the legacy streams",
        "schematic_components": len(schematic_references),
        "pcb_footprints": len(board_references),
        "matched_references": len(common_references),
        "missing_from_pcb": sorted(set(schematic_references) - set(board_references)),
        "missing_from_schematic": sorted(set(board_references) - set(schematic_references)),
        "footprint_mismatches": [
            {
                "reference": reference,
                "schematic": schematic_references[reference],
                "pcb": board_references[reference],
            }
            for reference in common_references
            if schematic_references[reference] and board_references[reference]
            and schematic_references[reference].casefold() != board_references[reference].casefold()
        ],
    }
    (destination / "schematic-pcb-reconciliation.json").write_text(
        json.dumps(reconciliation, indent=2) + "\n", encoding="utf-8"
    )
    return result
