from __future__ import annotations

import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

from .binary_primitive import KicadString

ASCII_HEADER = "Protel for Windows - Schematic Capture Ascii File Version 1.2 - 2.0"
BINARY_HEADER = b"DProtel for Windows - Schematic Capture Binary File Version 1.2 - 2.0"


class SchematicParseError(ValueError):
    pass


@dataclass
class Graphic:
    kind: str
    points: list[tuple[float, float]] = field(default_factory=list)
    args: tuple[float, ...] = ()
    text: str = ""
    unit: int = 1
    stroke_color: tuple[int, int, int, float] | None = None
    fill_color: tuple[int, int, int, float] | None = None


@dataclass
class SymbolDefinition:
    name: str
    aliases: set[str]
    graphics: list[Graphic] = field(default_factory=list)
    pins: list[dict[str, object]] = field(default_factory=list)
    footprint: str = ""
    demorgan_graphics: list[Graphic] = field(default_factory=list)
    demorgan_pins: list[dict[str, object]] = field(default_factory=list)
    ieee_graphics: list[Graphic] = field(default_factory=list)
    ieee_pins: list[dict[str, object]] = field(default_factory=list)
    description: str = ""
    footprints: tuple[str, ...] = ()
    fields: tuple[str, ...] = ()


@dataclass
class PlacedSymbol:
    library_name: str
    footprint: str
    x: float
    y: float
    rotation: int = 0
    mirror_x: bool = False
    unit: int = 1
    body_style: int = 0
    reference: str = ""
    value: str = ""


@dataclass
class SheetLink:
    x: float
    y: float
    width: float
    height: float
    target: str
    entries: list[tuple[str, str, float, float, int]] = field(default_factory=list)


@dataclass
class SchematicModel:
    source: Path
    title: str = ""
    sheet_width: float = 2000
    sheet_height: float = 1500
    definitions: dict[str, SymbolDefinition] = field(default_factory=dict)
    placements: list[PlacedSymbol] = field(default_factory=list)
    wires: list[tuple[tuple[float, float], ...]] = field(default_factory=list)
    buses: list[tuple[tuple[float, float], ...]] = field(default_factory=list)
    bus_entries: list[tuple[tuple[float, float], tuple[float, float]]] = field(default_factory=list)
    junctions: list[tuple[float, float]] = field(default_factory=list)
    labels: list[tuple[float, float, str, int]] = field(default_factory=list)
    power_labels: list[tuple[float, float, str]] = field(default_factory=list)
    texts: list[tuple[float, float, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    explicit_pin_nets: dict[tuple[str, str], str] = field(default_factory=dict)
    hyperlinks: list[tuple[float, float, str]] = field(default_factory=list)
    sheet_links: list[SheetLink] = field(default_factory=list)


def _tokens(line: str) -> list[str]:
    try:
        return shlex.split(line, comments=False, posix=True)
    except ValueError:
        return line.strip().split()


def _quoted_values(line: str) -> list[str]:
    return re.findall(r"'([^']*)'", line)


def _protel_color(value: int) -> tuple[int, int, int, float]:
    return value & 0xFF, (value >> 8) & 0xFF, (value >> 16) & 0xFF, 1.0


def _numbers(values: list[str]) -> list[float]:
    result: list[float] = []
    for value in values:
        try:
            result.append(float(value))
        except ValueError:
            break
    return result


def _parse_symbol_graphic(record: str, values: list[str]) -> Graphic | None:
    if record == "Line" and len(values) >= 4:
        nums = _numbers(values)
        color = _protel_color(int(nums[6])) if len(nums) > 6 else None
        return Graphic("line", [(nums[0], nums[1]), (nums[2], nums[3])], tuple(nums[4:]), stroke_color=color)
    if record == "Polyline" and len(values) >= 5:
        nums = _numbers(values)
        count = int(nums[4])
        coords = nums[5 : 5 + count * 2]
        stroke = _protel_color(int(nums[2])) if len(nums) > 2 else None
        return Graphic("polyline", list(zip(coords[0::2], coords[1::2])), tuple(nums[:4]), stroke_color=stroke)
    if record == "Polygon" and len(values) >= 6:
        nums = _numbers(values)
        count = int(nums[5])
        coords = nums[6 : 6 + count * 2]
        stroke = _protel_color(int(nums[1])) if len(nums) > 1 else None
        fill = _protel_color(int(nums[2])) if len(nums) > 3 and int(nums[3]) else None
        return Graphic("polyline", list(zip(coords[0::2], coords[1::2])), tuple(nums[:5]), stroke_color=stroke, fill_color=fill)
    if record == "Rectangle" and len(values) >= 4:
        nums = _numbers(values)
        stroke = _protel_color(int(nums[5])) if len(nums) > 5 else None
        fill = _protel_color(int(nums[6])) if len(nums) > 7 and int(nums[7]) else None
        return Graphic("rectangle", [(nums[0], nums[1]), (nums[2], nums[3])], tuple(nums[4:]), stroke_color=stroke, fill_color=fill)
    if record == "EllipticalArc" and len(values) >= 8:
        nums = _numbers(values)
        color = _protel_color(int(nums[7])) if len(nums) > 7 else None
        # Radii are stored pre-scaled to mm (matching the binary parser's convention),
        # unlike points which stay in the shared "unit" domain until kicad.py renders them.
        return Graphic("arc", [(nums[0], nums[1])], (nums[2] * 0.254, nums[3] * 0.254, nums[5], nums[6]), stroke_color=color)
    if record == "Arc" and len(values) >= 6:
        nums = _numbers(values)
        color = _protel_color(int(nums[6])) if len(nums) > 6 else None
        radius = nums[2] * 0.254
        return Graphic("arc", [(nums[0], nums[1])], (radius, radius, nums[4], nums[5]), stroke_color=color)
    if record == "Ellipse" and len(values) >= 4:
        nums = _numbers(values)
        stroke = _protel_color(int(nums[5])) if len(nums) > 5 else None
        fill = _protel_color(int(nums[6])) if len(nums) > 7 and int(nums[7]) else None
        return Graphic("ellipse", [(nums[0], nums[1])], (nums[2] * 0.254, nums[3] * 0.254), stroke_color=stroke, fill_color=fill)
    if record == "Label":
        quoted = _quoted_values(" ".join([record, *values]))
        nums = _numbers(values)
        if len(nums) >= 2 and quoted:
            return Graphic("label", [(nums[0], nums[1])], tuple(nums[2:]), KicadString(quoted[-1]))
    return None


def parse_ascii_schematic(data: bytes, source: Path) -> SchematicModel:
    try:
        text = data.decode("cp1252")
    except UnicodeDecodeError as exc:
        raise SchematicParseError(f"Cannot decode Protel ASCII schematic: {exc}") from exc
    lines = text.splitlines()
    if not lines or lines[0].strip() != ASCII_HEADER:
        raise SchematicParseError("Not a Protel 99SE ASCII schematic")

    model = SchematicModel(source=source)
    current_symbol: SymbolDefinition | None = None
    collecting_header: list[str] = []
    in_library = False
    in_sheet = False
    in_graphics = False
    graphics_section = "normal"
    symbol_unit = 0

    for raw in lines:
        stripped = raw.strip()
        if stripped == "Library":
            in_library = True
            continue
        if stripped == "EndLibrary":
            in_library = False
            current_symbol = None
            continue
        if stripped.startswith("Sheet") and stripped == "Sheet":
            in_sheet = True
            continue
        if stripped.startswith("EndSheet"):
            in_sheet = False
            continue

        values = _tokens(stripped)
        if not values:
            if current_symbol is not None and not in_graphics:
                collecting_header.append("")
            continue
        record = values[0]

        if in_library and record == "Component":
            collecting_header = []
            current_symbol = SymbolDefinition(name="", aliases=set())
            in_graphics = False
            graphics_section = "normal"
            symbol_unit = 0
            continue
        if in_library and record == "EndComponent" and current_symbol:
            nonempty = [value.strip() for value in collecting_header if value.strip()]
            aliases = set(nonempty[2:])
            name = next((value for value in reversed(nonempty) if value and not value.startswith("=")), f"symbol_{len(model.definitions) + 1}")
            current_symbol.name = name
            current_symbol.aliases = aliases | {name}
            model.definitions[name] = current_symbol
            current_symbol = None
            collecting_header = []
            continue
        if in_library and current_symbol:
            # Each unit's primitives are grouped into three successive sections:
            # Normal (default body), DeMorgan (alternate), and IEEE (alternate)
            # representations. Graphics/pins outside these markers are header text.
            if record == "Part":
                in_graphics = True
                graphics_section = "normal"
                symbol_unit += 1
                continue
            if record == "EndNormalPart":
                graphics_section = "demorgan"
                continue
            if record == "EndDeMorganPart":
                graphics_section = "ieee"
                continue
            if record == "EndIEEEPart" or record == "EndPart":
                in_graphics = False
                continue
            if in_graphics:
                pins = current_symbol.pins if graphics_section == "normal" else (
                    current_symbol.demorgan_pins if graphics_section == "demorgan" else current_symbol.ieee_pins
                )
                graphics = current_symbol.graphics if graphics_section == "normal" else (
                    current_symbol.demorgan_graphics if graphics_section == "demorgan" else current_symbol.ieee_graphics
                )
                if record == "Pin":
                    nums = _numbers(values[1:])
                    quoted = _quoted_values(stripped)
                    if len(nums) >= 11 and len(quoted) >= 2:
                        pins.append(
                            {"x": nums[7], "y": nums[8], "length": nums[6], "orientation": int(nums[9]), "name": KicadString(quoted[-2]), "number": quoted[-1], "unit": max(symbol_unit, 1), "hidden": bool(nums[3]), "show_name": bool(nums[4]), "show_number": bool(nums[5]), "electrical": int(nums[2])}
                        )
                else:
                    graphic = _parse_symbol_graphic(record, values[1:])
                    if graphic:
                        graphic.unit = max(symbol_unit, 1)
                        graphics.append(graphic)
                continue
            collecting_header.append(stripped)
            continue

        if in_sheet:
            nums = _numbers(values[1:])
            quoted = _quoted_values(stripped)
            if record == "Wire" and len(nums) >= 6:
                count = int(nums[3])
                points = list(zip(nums[4 : 4 + count * 2 : 2], nums[5 : 4 + count * 2 : 2]))
                if len(points) >= 2:
                    model.wires.append(tuple(points))
            elif record == "Bus" and len(nums) >= 6:
                count = int(nums[3])
                points = list(zip(nums[4 : 4 + count * 2 : 2], nums[5 : 4 + count * 2 : 2]))
                if len(points) >= 2:
                    model.buses.append(tuple(points))
            elif record == "BusEntry" and len(nums) >= 4:
                model.bus_entries.append(((nums[0], nums[1]), (nums[2], nums[3])))
            elif record == "Junction" and len(nums) >= 2:
                model.junctions.append((nums[0], nums[1]))
            elif record == "NetLabel" and len(nums) >= 2 and quoted:
                model.labels.append((nums[0], nums[1], KicadString(quoted[-1]), int(nums[2]) if len(nums) > 2 else 0))
            elif record == "PowerObject" and len(nums) >= 2 and quoted:
                model.power_labels.append((nums[0], nums[1], KicadString(quoted[-1])))
            elif record == "Part" and len(nums) >= 2 and len(quoted) >= 2:
                model.placements.append(
                    PlacedSymbol(
                        library_name=quoted[-2],
                        footprint=quoted[-1],
                        x=nums[0],
                        y=nums[1],
                        rotation=int(nums[2]) if len(nums) > 2 else 0,
                        mirror_x=bool(len(nums) > 3 and nums[3]),
                    )
                )
            elif record == "Designator" and quoted and model.placements:
                model.placements[-1].reference = quoted[-1]
            elif record == "PartType" and quoted and model.placements:
                model.placements[-1].value = quoted[-1]
            elif record == "Label" and len(nums) >= 2 and quoted:
                model.texts.append((nums[0], nums[1], KicadString(quoted[-1])))

    if not (model.placements or model.wires or model.labels or model.definitions):
        raise SchematicParseError("ASCII schematic contains no supported drawing objects")
    model.title = source.stem
    return model


def parse_schematic(path: Path | str) -> SchematicModel:
    source = Path(path).resolve()
    data = source.read_bytes()
    if data.startswith(b"Protel for Windows - Schematic Capture Ascii"):
        return parse_ascii_schematic(data, source)
    if data.startswith(BINARY_HEADER):
        from .binary import parse_binary_schematic

        return parse_binary_schematic(data, source)
    raise SchematicParseError("Unknown schematic format")
