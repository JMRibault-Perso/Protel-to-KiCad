from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .converter import convert_file


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="protel-to-kicad",
        description="Extract Protel 99SE DDB files and migrate supported schematics to KiCad 10.",
    )
    parser.add_argument("input", type=Path, help="Input .DDB, .Sch, .Pcb, or schematic .Lib file")
    parser.add_argument("-o", "--output", type=Path, help="Output directory")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = convert_file(args.input, args.output)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if result.project_file:
        print(f"KiCad project: {result.project_file}")
    else:
        print("No KiCad project created: no schematics could be converted.")
    print(f"Converted schematics: {len(result.converted)}")
    print(f"Converted PCBs: {len(result.converted_pcbs)}")
    for pcb in result.converted_pcbs:
        print(
            f"  {pcb.source} -> {pcb.output} "
            f"({pcb.footprints} footprints, {pcb.tracks} tracks, {pcb.vias} vias, "
            f"{pcb.nets} nets, {pcb.outline_segments} outline segments)"
        )
    print(f"Converted symbol libraries: {len(result.converted_libraries)}")
    for library in result.converted_libraries:
        print(f"  {library.source} -> {library.output} ({library.symbols} symbols)")
    for item in result.converted:
        print(f"  {item.source} -> {item.output}")
    if result.skipped:
        print(f"Skipped: {len(result.skipped)}", file=sys.stderr)
        for message in result.skipped:
            print(f"  {message}", file=sys.stderr)
    if result.warnings:
        print(f"Warnings: {len(result.warnings)}", file=sys.stderr)
        for message in result.warnings:
            print(f"  {message}", file=sys.stderr)
    print(f"Migration report: {result.output_dir / 'migration-report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
