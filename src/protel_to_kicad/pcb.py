from __future__ import annotations

from io import BytesIO
from pathlib import Path
import re

from .binary_pcb import Board
from .binary_primitive import ProtelString


class PcbParseError(ValueError):
    pass


class _NamedBytesIO(BytesIO):
    def __init__(self, data: bytes, name: str):
        super().__init__(data)
        self.name = name


def extract_pin_nets(data: bytes, source: Path, project_name: str) -> dict[tuple[str, str], str]:
    file = _NamedBytesIO(data, str(source))
    reader = ProtelString(file)
    header = reader()
    file.seek(0)
    if header == "PCB 3.0 Binary File":
        board = Board.from_protel_bin(project_name, file, version=3)
    elif header == "PCB 4.0 Binary File":
        board = Board.from_protel_bin(project_name, file)
    else:
        board = Board.from_protel_ascii(project_name, file)

    result: dict[tuple[str, str], str] = {}
    for footprint in board.fps:
        reference = next(
            (
                str(primitive.get("TEXT", ""))
                for primitive in footprint.get("prims", [])
                if primitive.get("DESIGNATOR") == "True"
            ),
            "",
        )
        if not reference:
            continue
        for primitive in footprint.get("prims", []):
            if primitive.get("RECORD") != "Pad":
                continue
            net_id = primitive.get("NET")
            if not isinstance(net_id, int):
                continue
            net = board.nets.get(net_id + 1, {})
            net_name = str(net.get("NAME", ""))
            if net_name:
                result[(reference, str(primitive.get("NAME", "")))] = net_name
    return result


def export_footprint_library(board_file: Path, library_dir: Path) -> int:
    text = board_file.read_text(encoding="utf-8")
    library_dir.mkdir(parents=True, exist_ok=True)
    exported = 0
    position = 0
    while True:
        start = text.find('  (footprint "', position)
        if start < 0:
            break
        depth = 0
        quoted = False
        escaped = False
        end = start + len('  (footprint')
        for index in range(start, len(text)):
            char = text[index]
            if escaped:
                escaped = False
            elif char == "\\" and quoted:
                escaped = True
            elif char == '"':
                quoted = not quoted
            elif not quoted:
                if char == "(":
                    depth += 1
                elif char == ")":
                    depth -= 1
                    if depth == 0:
                        end = index + 1
                        break
        block = text[start:end]
        position = end
        match = re.search(r'^  \(footprint ".*?:([^":]+)"', block)
        if not match:
            continue
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", match.group(1))
        target = library_dir / f"{name}.kicad_mod"
        if target.exists():
            continue
        block = re.sub(r'^  \(footprint ".*?:([^":]+)"', r'(footprint "\1"\n\t(version 20240108)\n\t(generator "protel-to-kicad")', block, count=1)
        block = re.sub(r'^\s{4}\(at [-+0-9.]+ [-+0-9.]+ [-+0-9.]+\)\r?\n', "", block, count=1, flags=re.M)
        block = re.sub(r'\n[ \t]+\(net \d+ "[^"\n]*"\)', "", block)
        block = re.sub(r'\(fp_text reference "[^"]*"', '(property "Reference" "REF**"', block)
        block = re.sub(r'\(fp_text value "[^"]*"', '(property "Value" "VALUE"', block)
        block = re.sub(r'\n[ \t]*\(attr [^\n\)]*(?: board_only)?\)', "", block, count=1)
        target.write_text(block.strip() + "\n", encoding="utf-8")
        exported += 1
    return exported


def extract_footprint_assignments(data: bytes, source: Path, project_name: str) -> dict[str, str]:
    file = _NamedBytesIO(data, str(source))
    reader = ProtelString(file)
    header = reader()
    file.seek(0)
    try:
        board = Board.from_protel_bin(project_name, file, version=3 if header == "PCB 3.0 Binary File" else 4)
    except Exception as exc:
        raise PcbParseError(f"failed to parse Protel PCB components: {exc}") from exc
    assignments: dict[str, str] = {}
    for footprint in board.fps:
        reference = next(
            (
                str(primitive.get("TEXT", ""))
                for primitive in footprint.get("prims", [])
                if primitive.get("DESIGNATOR") == "True"
            ),
            "",
        )
        if reference:
            assignments[reference] = str(footprint.get("libref", ""))
    return assignments


def extract_design_rules(data: bytes, source: Path, project_name: str) -> dict[str, object]:
    file = _NamedBytesIO(data, str(source))
    reader = ProtelString(file)
    header = reader()
    file.seek(0)
    try:
        board = Board.from_protel_bin(project_name, file, version=3 if header == "PCB 3.0 Binary File" else 4)
    except Exception as exc:
        raise PcbParseError(f"failed to parse Protel PCB rules: {exc}") from exc

    rules: dict[str, float] = {}
    net_defaults: dict[str, float] = {}
    custom: list[dict[str, object]] = []
    for rule in board.rules:
        if str(rule.get("ENABLED", "TRUE")).upper() != "TRUE":
            continue
        kind = rule.get("RULEKIND", "")
        if not (rule.get("SCOPE1_0_KIND") == "Board" and rule.get("SCOPE2_0_KIND") == "Board"):
            custom.append(rule)
            continue
        if kind == "Clearance" and rule.get("GAP"):
            rules["min_clearance"] = Board("", BytesIO()).to_mm(rule["GAP"])
            net_defaults["clearance"] = rules["min_clearance"]
        elif kind == "Width":
            if rule.get("MINLIMIT"):
                rules["min_track_width"] = Board("", BytesIO()).to_mm(rule["MINLIMIT"])
            if rule.get("PREFEREDWIDTH"):
                net_defaults["track_width"] = Board("", BytesIO()).to_mm(rule["PREFEREDWIDTH"])
        elif kind == "RoutingVias":
            if rule.get("MINHOLEWIDTH"):
                net_defaults["via_drill"] = Board("", BytesIO()).to_mm(rule["MINHOLEWIDTH"])
                rules["min_through_hole_diameter"] = net_defaults["via_drill"]
            if rule.get("MINWIDTH"):
                net_defaults["via_diameter"] = Board("", BytesIO()).to_mm(rule["MINWIDTH"])
        elif kind == "SolderMaskExpansion" and rule.get("EXPANSION"):
            rules["solder_mask_to_copper_clearance"] = Board("", BytesIO()).to_mm(rule["EXPANSION"])
        elif kind == "MinimumAnnularRing":
            value = rule.get("MINIMUMRING", rule.get("MINIMUM"))
            if value:
                rules["min_via_annular_width"] = Board("", BytesIO()).to_mm(value)
        elif kind == "HoleSize" and rule.get("MINLIMIT"):
            rules["min_through_hole_diameter"] = Board("", BytesIO()).to_mm(rule["MINLIMIT"])
    return {"rules": rules, "net_defaults": net_defaults, "custom_rules": custom, "polygons": len(board.polygons)}


def _append_gerber_outline(output: Path, outline_data: bytes, board: Board) -> int:
    text = outline_data.decode("latin-1", errors="ignore")
    unit_factor = 25.4 if "%MOIN*%" in text else 1.0
    format_match = re.search(r"%FSLAX(\d)(\d)Y\1\2\*%", text)
    decimal_places = int(format_match.group(2)) if format_match else 4
    apertures: dict[int, float] = {}
    for aperture, width in re.findall(r"%ADD(\d+)C,([0-9.]+)\*%", text):
        apertures[int(aperture)] = float(width) * unit_factor

    x: float | None = None
    y: float | None = None
    current: tuple[float, float] | None = None
    aperture_width = 0.1
    segments: list[tuple[tuple[float, float], tuple[float, float], float]] = []
    for line in text.splitlines():
        aperture_match = re.fullmatch(r"D(\d+)\*", line.strip())
        if aperture_match:
            aperture_width = apertures.get(int(aperture_match.group(1)), aperture_width)
            continue
        x_match = re.search(r"X(-?\d+)", line)
        y_match = re.search(r"Y(-?\d+)", line)
        if x_match:
            x = int(x_match.group(1)) / (10 ** decimal_places) * unit_factor
        if y_match:
            y = int(y_match.group(1)) / (10 ** decimal_places) * unit_factor
        if x is None or y is None:
            continue
        point = (x, y)
        if line.rstrip().endswith("D02*"):
            current = point
        elif line.rstrip().endswith("D01*"):
            if current and current != point:
                segments.append((current, point, aperture_width))
            current = point

    if not segments:
        return 0
    track_x = [
        track[axis] * 0.0254
        for track in board.tracks
        if track.get("RECORD") == "Track"
        for axis in ("X1", "X2")
    ]
    track_y = [
        track[axis] * 0.0254
        for track in board.tracks
        if track.get("RECORD") == "Track"
        for axis in ("Y1", "Y2")
    ]
    all_x = [point for segment in segments for point in (segment[0][0], segment[1][0])]
    all_y = [point for segment in segments for point in (segment[0][1], segment[1][1])]
    shift_x = ((min(all_x) + max(all_x)) / 2) - ((min(track_x) + max(track_x)) / 2) if track_x else 0.0
    shift_y = ((min(all_y) + max(all_y)) / 2) - ((min(track_y) + max(track_y)) / 2) if track_y else 0.0

    board_text = output.read_text(encoding="utf-8")
    outline_lines: list[str] = []
    for start, end, width in segments:
        x1, y1 = board.to_point((start[0] - shift_x) / 0.0254, (start[1] - shift_y) / 0.0254)
        x2, y2 = board.to_point((end[0] - shift_x) / 0.0254, (end[1] - shift_y) / 0.0254)
        outline_lines.append(
            f'  (gr_line (start {x1:.3f} {y1:.3f}) (end {x2:.3f} {y2:.3f}) '
            f'(stroke (width {width:.4f}) (type solid)) (layer "Edge.Cuts"))'
        )
    output.write_text(board_text.rsplit(")", 1)[0] + "\n".join(outline_lines) + "\n)\n", encoding="utf-8")
    return len(segments)


def convert_pcb(
    data: bytes,
    source: Path,
    output: Path,
    project_name: str,
    outline_data: bytes | None = None,
) -> dict[str, int]:
    file = _NamedBytesIO(data, str(source))
    reader = ProtelString(file)
    header = reader()
    file.seek(0)

    try:
        if header == "PCB 3.0 Binary File":
            board = Board.from_protel_bin(project_name, file, version=3)
        elif header == "PCB 4.0 Binary File":
            board = Board.from_protel_bin(project_name, file)
        else:
            board = Board.from_protel_ascii(project_name, file)
    except (EOFError, IndexError, KeyError, RuntimeError, ValueError) as exc:
        raise PcbParseError(f"failed to parse Protel PCB: {exc}") from exc

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as target:
        board.to_kicad7(target, str(output.parent / f"{output.stem}.pretty"))
    outline_segments = _append_gerber_outline(output, outline_data, board) if outline_data else 0

    return {
        "footprints": len(board.fps),
        "tracks": len(board.tracks),
        "vias": len(board.vias),
        "free_pads": len(board.freepads),
        "nets": max(len(board.nets) - 1, 0),
        "outline_segments": outline_segments,
    }
