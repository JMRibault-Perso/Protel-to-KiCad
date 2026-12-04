from __future__ import annotations

import struct
from io import BytesIO
from pathlib import Path

from .binary_primitive import KicadString, Primitive, ProtelString
from .sch import Graphic, PlacedSymbol, SchematicModel, SchematicParseError, SheetLink, SymbolDefinition

BINARY_LIBRARY_HEADER = b"Protel for Windows - Schematic Library Editor Binary File Version 1.2 - 2.0"


class _NamedBytesIO(BytesIO):
    def __init__(self, data: bytes, name: str):
        super().__init__(data)
        self.name = name


def _read16(file: BytesIO) -> int:
    raw = file.read(2)
    if len(raw) != 2:
        raise SchematicParseError("Truncated Protel binary schematic")
    return struct.unpack("<h", raw)[0]


def _read_symbol_body(file: BytesIO, variants: list[str], source: Path) -> SymbolDefinition:
    ps = ProtelString(file)
    name = variants[0] if variants else source.stem
    ps()  # Symbol name repeated in the body.
    description = ps()
    footprints = [ps() for _ in range(4)]
    fields = tuple(ps() for _ in range(8))
    default_designator = ps()
    ps()  # Sheet part filename.
    part_count = _read16(file)

    graphics: list[Graphic] = []
    pins: list[dict[str, object]] = []
    demorgan_graphics: list[Graphic] = []
    demorgan_pins: list[dict[str, object]] = []
    ieee_graphics: list[Graphic] = []
    ieee_pins: list[dict[str, object]] = []
    primitive = Primitive()
    for part_index in range(max(part_count, 0)):
        if len(file.read(4)) != 4:
            raise SchematicParseError("Truncated Protel symbol part")
        while True:
            item = primitive.read_bin(file)
            if item is None:
                break
            _collect_symbol_item(item, graphics, pins, part_index + 1)
        while True:
            item = primitive.read_bin(file)
            if item is None:
                break
            _collect_symbol_item(item, demorgan_graphics, demorgan_pins, part_index + 1)
        while True:
            item = primitive.read_bin(file)
            if item is None:
                break
            _collect_symbol_item(item, ieee_graphics, ieee_pins, part_index + 1)

    unit_numbers = {int(pin.get("unit", 1)) for pin in pins}
    if len(unit_numbers) > 1:
        common_power_pins = {
            str(pin["number"]): pin
            for pin in pins
            if int(pin.get("electrical", 4)) == 7
            and sum(other["number"] == pin["number"] for other in pins) == len(unit_numbers)
        }
        if common_power_pins:
            pins = [pin for pin in pins if str(pin["number"]) not in common_power_pins]
            pins.extend({**pin, "unit": 0, "hidden": True} for pin in common_power_pins.values())

    definition = SymbolDefinition(
        name=name,
        aliases=set(variants) | {name},
        graphics=graphics,
        pins=pins,
        footprint=next((footprint for footprint in footprints if footprint), ""),
        description=description,
        footprints=tuple(footprints),
        fields=fields,
        demorgan_graphics=demorgan_graphics,
        demorgan_pins=demorgan_pins,
        ieee_graphics=ieee_graphics,
        ieee_pins=ieee_pins,
    )
    definition_alias = next((alias for alias in variants if alias), "")
    if definition_alias and default_designator:
        definition.aliases.add(definition_alias)
    if description:
        definition.aliases.add(description)
    return definition


def _read_symbol(file: BytesIO, source: Path) -> SymbolDefinition:
    ps = ProtelString(file)
    variant_count = _read16(file)
    variants = [ps() for _ in range(max(variant_count, 0))]
    return _read_symbol_body(file, variants, source)


def parse_binary_library(data: bytes, source: Path) -> tuple[str, list[SymbolDefinition]]:
    if len(data) < 2 or data[1:1 + len(BINARY_LIBRARY_HEADER)] != BINARY_LIBRARY_HEADER:
        raise SchematicParseError("Not a Protel 99SE binary schematic library")

    file = _NamedBytesIO(data, str(source))
    ps = ProtelString(file)
    ps()
    if len(file.read(4)) != 4:
        raise SchematicParseError("Truncated Protel binary library header")
    library_name = ps() or source.stem
    if len(file.read(11)) != 11:
        raise SchematicParseError("Truncated Protel binary library metadata")
    font_count = _read16(file)
    for _ in range(max(font_count, 0)):
        if len(file.read(8)) != 8:
            raise SchematicParseError("Truncated Protel library font table")
        ps()

    definitions: list[SymbolDefinition] = []
    symbol_count = _read16(file)
    for _ in range(max(symbol_count, 0)):
        if len(file.read(4)) != 4:
            raise SchematicParseError("Truncated Protel library directory offset")
        offset = struct.unpack("<i", file.getvalue()[file.tell() - 4:file.tell()])[0]
        variant_count = _read16(file)
        variants = [ps() for _ in range(max(variant_count, 0))]
        resume = file.tell()
        if offset <= 0 or offset >= len(data):
            raise SchematicParseError(f"Invalid Protel library symbol offset {offset}")
        file.seek(offset)
        definitions.append(_read_symbol_body(file, variants, source))
        file.seek(resume)
    return library_name, definitions


def _mm_to_units(value: float) -> float:
    return value / 0.254


def _point(x: float, y: float) -> tuple[float, float]:
    return _mm_to_units(x), _mm_to_units(y)


def _color(value) -> tuple[int, int, int, float] | None:
    if not value or len(value) < 3:
        return None
    red, green, blue = int(value[0]), int(value[1]), int(value[2])
    alpha = max(0.0, min(1.0, (255 - int(value[3])) / 255 if len(value) > 3 else 1.0))
    return red, green, blue, alpha


def _collect_symbol_item(
    item: dict, graphics: list[Graphic], pins: list[dict[str, object]], unit: int = 1
) -> None:
    kind = item.get("type")
    if kind == "pin":
        pins.append(
            {
                "x": _mm_to_units(float(item["x"])),
                "y": _mm_to_units(float(item["y"])),
                "length": _mm_to_units(float(item["length"])),
                "orientation": int(float(item["rotation"]) / 90) % 4,
                "name": KicadString(str(item["name"])),
                "number": str(item["number"]),
                "unit": unit,
                "hidden": bool(item.get("hidden")),
                "show_name": bool(item.get("showname")),
                "show_number": bool(item.get("shownumber")),
                "electrical": int(item.get("electrical", 4)),
            }
        )
    elif kind == "line":
        graphics.append(
            Graphic(
                "line",
                [_point(item["x1"], item["y1"]), _point(item["x2"], item["y2"])],
                unit=unit,
                stroke_color=_color(item.get("color")),
            )
        )
    elif kind in {"polyline", "polygon"}:
        graphics.append(
            Graphic(
                "polyline",
                [_point(x, y) for x, y in item.get("points", [])],
                unit=unit,
                stroke_color=_color(item.get("border_color")),
                fill_color=_color(item.get("fill_color")) if item.get("drawsolid") else None,
            )
        )
    elif kind == "rectangle":
        graphics.append(
            Graphic(
                "rectangle",
                [_point(item["x1"], item["y1"]), _point(item["x2"], item["y2"])],
                unit=unit,
                stroke_color=_color(item.get("border_color")),
                fill_color=_color(item.get("fill_color")) if item.get("drawsolid") else None,
            )
        )
    elif kind == "text":
        graphics.append(Graphic("label", [_point(item["x"], item["y"])], text=KicadString(str(item["text"])), unit=unit))
    elif kind == "ellipse":
        graphics.append(
            Graphic(
                "ellipse",
                [_point(item["x"], item["y"])],
                (item["rx"], item["ry"]),
                unit=unit,
                stroke_color=_color(item.get("border_color")),
                fill_color=_color(item.get("fill_color")) if item.get("drawsolid") else None,
            )
        )
    elif kind == "arc":
        graphics.append(
            Graphic(
                "arc",
                [_point(item["x"], item["y"])],
                (item["rx"], item["ry"], item["sa"], item["ea"]),
                unit=unit,
                stroke_color=_color(item.get("color")),
            )
        )
    elif kind == "template":
        for child in item.get("prims", []):
            _collect_symbol_item(child, graphics, pins, unit)


def _read_sheet_primitives(file: BytesIO, model: SchematicModel) -> None:
    primitive = Primitive()
    while True:
        item = primitive.read_bin(file)
        if item is None:
            return
        kind = item.get("type")
        if kind == "component":
            reference = ""
            value = ""
            for child in item.get("prims", []):
                if child.get("type") == "part_designator":
                    reference = str(child.get("name", ""))
                elif child.get("type") == "part_type":
                    value = str(child.get("name", ""))
            model.placements.append(
                PlacedSymbol(
                    library_name=str(item["libref"]),
                    footprint=str(item.get("footprint", "")),
                    x=_mm_to_units(float(item["x"])),
                    y=_mm_to_units(float(item["y"])),
                    rotation=int(float(item["rotation"]) / 90) % 4,
                    mirror_x=bool(item.get("mirrored_y")),
                    unit=int(item.get("unit", 1) or 1),
                    body_style=int(item.get("mode", 0)),
                    reference=reference,
                    value=value,
                )
            )
        elif kind in {"wire", "bus"}:
            points = tuple(_point(x, y) for x, y in item.get("points", []))
            if len(points) >= 2:
                (model.wires if kind == "wire" else model.buses).append(points)
        elif kind == "junction":
            model.junctions.append(_point(item["x"], item["y"]))
        elif kind == "bus_entry":
            model.bus_entries.append(
                (_point(item["x1"], item["y1"]), _point(item["x2"], item["y2"]))
            )
        elif kind == "net_label":
            model.labels.append(
                (*_point(item["x"], item["y"]), KicadString(str(item["name"])), int(item.get("rotation", 0)) // 90)
            )
        elif kind == "powerobject":
            model.power_labels.append((*_point(item["x"], item["y"]), KicadString(str(item["name"]))))
        elif kind in {"text", "text_frame"}:
            x, y = _point(item.get("x", item.get("x1", 0)), item.get("y", item.get("y1", 0)))
            model.texts.append((x, y, KicadString(str(item["text"]))))
        elif kind == "sheet_symbol":
            sheet_name = ""
            for child in item.get("prims", []):
                if child.get("type") == "sheet_file_name":
                    sheet_name = str(child.get("name", ""))
            if sheet_name:
                entries: list[tuple[str, str, float, float, int]] = []
                for child in item.get("prims", []):
                    if child.get("type") == "sheet_net":
                        side = int(child.get("side", 0))
                        position = float(child.get("position", 0))
                        x = float(item["x"]) + (0 if side in {0, 1} else position)
                        y = float(item["y"]) + (position if side in {0, 1} else 0)
                        shape = {0: "bidirectional", 1: "output", 2: "input", 3: "bidirectional"}.get(int(child.get("iotype", 0)), "bidirectional")
                        entries.append((str(child.get("name", "")), shape, _mm_to_units(x), _mm_to_units(y), side))
                model.sheet_links.append(
                    SheetLink(
                        _mm_to_units(float(item["x"])),
                        _mm_to_units(float(item["y"])),
                        _mm_to_units(float(item["xsize"])),
                        _mm_to_units(float(item["ysize"])),
                        sheet_name,
                        entries,
                    )
                )
            else:
                model.warnings.append("Protel sheet symbol has no target filename")
        elif kind == "port":
            model.labels.append(
                (
                    _mm_to_units(float(item["x"])),
                    _mm_to_units(float(item["y"])),
                    KicadString(str(item["name"])),
                    0,
                )
            )
        elif kind in {"noerc", "template"}:
            model.warnings.append(f"Protel primitive '{kind}' was recognized but not emitted")


def parse_binary_schematic(data: bytes, source: Path) -> SchematicModel:
    prefix = b"DProtel for Windows - Schematic Capture Binary File Version 1.2 - 2.0"
    if not data.startswith(prefix) or len(data) < len(prefix) + 6:
        raise SchematicParseError("Not a Protel 99SE binary schematic")

    file = _NamedBytesIO(data, str(source))
    ps = ProtelString(file)
    ps()  # File header.
    if len(file.read(4)) != 4:
        raise SchematicParseError("Truncated Protel binary schematic header")

    font_count = _read16(file)
    for _ in range(max(font_count, 0)):
        if len(file.read(8)) != 8:
            raise SchematicParseError("Truncated Protel font table")
        ps()

    model = SchematicModel(source=source)
    symbol_count = _read16(file)
    for _ in range(max(symbol_count, 0)):
        definition = _read_symbol(file, source)
        model.definitions[definition.name] = definition

    organization = ps()
    addresses = [ps() for _ in range(4)]
    title = ps()
    ps()  # document number
    ps()  # revision
    try:
        _read16(file)  # page number
        _read16(file)  # page total
        file.read(2)
        file.read(2)  # electrical grid
        file.read(1)
        file.read(11)
        file.read(1)  # title block mode
        file.read(1)
        file.read(1)  # portrait
        file.read(1)  # border
        file.read(1)  # title block
        file.read(4)
        file.read(4)
        file.read(1)  # snap enabled
        file.read(2)  # snap size
        file.read(1)  # grid visible
        file.read(2)  # grid size
        width = _read16(file)
        height = _read16(file)
        file.read(1)  # custom style
    except (IndexError, struct.error) as exc:
        raise SchematicParseError("Invalid Protel workspace header") from exc

    model.title = title or source.stem
    model.sheet_width = abs(width)
    model.sheet_height = abs(height)
    if organization or any(addresses):
        model.warnings.append("Protel organization/address metadata is not currently emitted")
    _read_sheet_primitives(file, model)
    return model
