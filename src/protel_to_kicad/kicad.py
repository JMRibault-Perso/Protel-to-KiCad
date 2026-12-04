from __future__ import annotations

import json
import math
import re
import uuid
from pathlib import Path

from .sch import Graphic, SchematicModel, SymbolDefinition

SCALE = 0.254
NAMESPACE = uuid.UUID("6b1ab7ac-b3ac-4f83-a45f-ae1c7f8d2cb8")


def _qid(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_")
    return value or "symbol"


def _s(value: object) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def _n(value: float) -> str:
    value = round(float(value), 4)
    return str(int(value)) if value.is_integer() else f"{value:.4f}".rstrip("0").rstrip(".")


def _uuid(name: str) -> str:
    return str(uuid.uuid5(NAMESPACE, name))


def _pt(x: float, y: float) -> tuple[float, float]:
    return x * SCALE, y * SCALE


def _sheet_transform(model: SchematicModel):
    points: list[tuple[float, float]] = []
    for wire in (*model.wires, *model.buses):
        points.extend(wire)
    points.extend(start for start, _end in model.bus_entries)
    points.extend(end for _start, end in model.bus_entries)
    points.extend(model.junctions)
    points.extend((x, y) for x, y, _name, _orientation in model.labels)
    points.extend((x, y) for x, y, _name in model.power_labels)
    points.extend((placement.x, placement.y) for placement in model.placements)
    if not points:
        return lambda x, y: _pt(x, y)

    min_x = min(x for x, _y in points) * SCALE
    max_x = max(x for x, _y in points) * SCALE
    min_y = min(y for _x, y in points) * SCALE
    max_y = max(y for _x, y in points) * SCALE
    page_width = 594.0
    page_height = 420.0
    center_x = (min_x + max_x) / 2
    center_y = (min_y + max_y) / 2

    def transform(x: float, y: float) -> tuple[float, float]:
        return page_width / 2 + x * SCALE - center_x, page_height / 2 - (y * SCALE - center_y)

    return transform


def _graphic_lines(graphic: Graphic, indent: str) -> list[str]:
    lines: list[str] = []
    stroke_color = (
        f" (color {graphic.stroke_color[0]} {graphic.stroke_color[1]} {graphic.stroke_color[2]} {graphic.stroke_color[3]:.3f})"
        if graphic.stroke_color
        else ""
    )
    fill = f"(type color) (color {graphic.fill_color[0]} {graphic.fill_color[1]} {graphic.fill_color[2]} {graphic.fill_color[3]:.3f})" if graphic.fill_color else "(type none)"
    if graphic.kind == "line" and len(graphic.points) == 2:
        a, b = (_pt(*point) for point in graphic.points)
        lines.extend([
            f"{indent}(polyline",
            f"{indent}\t(pts (xy {_n(a[0])} {_n(a[1])}) (xy {_n(b[0])} {_n(b[1])}))",
            f"{indent}\t(stroke (width 0.254) (type default){stroke_color})",
            f"{indent}\t(fill {fill})",
            f"{indent})",
        ])
    elif graphic.kind in {"polyline", "rectangle"} and graphic.points:
        points = [_pt(*point) for point in graphic.points]
        if graphic.kind == "rectangle":
            lines.extend([
                f"{indent}(rectangle",
                f"{indent}\t(start {_n(points[0][0])} {_n(points[0][1])})",
                f"{indent}\t(end {_n(points[1][0])} {_n(points[1][1])})",
                f"{indent}\t(stroke (width 0.254) (type default){stroke_color})",
                f"{indent}\t(fill {fill})",
                f"{indent})",
            ])
        else:
            point_text = " ".join(f"(xy {_n(x)} {_n(y)})" for x, y in points)
            lines.extend([
                f"{indent}(polyline",
                f"{indent}\t(pts {point_text})",
                f"{indent}\t(stroke (width 0.254) (type default){stroke_color})",
                f"{indent}\t(fill {fill})",
                f"{indent})",
            ])
    elif graphic.kind in {"arc", "ellipse"} and graphic.points:
        cx, cy = _pt(*graphic.points[0])
        radius_x = float(graphic.args[0])
        radius_y = float(graphic.args[1]) if len(graphic.args) > 1 else radius_x
        if graphic.kind == "ellipse":
            radius = min(radius_x, radius_y)
            lines.extend([
                f"{indent}(circle",
                f"{indent}\t(center {_n(cx)} {_n(cy)}) (radius {_n(radius)})",
                f"{indent}\t(stroke (width 0.254) (type default){stroke_color})",
                f"{indent}\t(fill {fill})",
                f"{indent})",
            ])
        elif len(graphic.args) >= 4:
            start_angle = float(graphic.args[2])
            end_angle = float(graphic.args[3])
            if math.isclose(start_angle, end_angle, abs_tol=0.01):
                angles = [start_angle + index * 360 / 48 for index in range(49)]
            else:
                sweep = (end_angle - start_angle) % 360
                if sweep == 0:
                    sweep = 360
                angles = [start_angle + index * sweep / 48 for index in range(49)]
            points = [
                (
                    cx + radius_x * math.cos(math.radians(angle)),
                    cy + radius_y * math.sin(math.radians(angle)),
                )
                for angle in angles
            ]
            point_text = " ".join(f"(xy {_n(x)} {_n(y)})" for x, y in points)
            lines.extend([
                f"{indent}(polyline",
                f"{indent}\t(pts {point_text})",
                f"{indent}\t(stroke (width 0.254) (type default){stroke_color})",
                f"{indent}\t(fill {fill})",
                f"{indent})",
            ])
    elif graphic.kind == "label" and graphic.points:
        x, y = _pt(*graphic.points[0])
        lines.extend([
            f"{indent}(text {_s(graphic.text)}",
            f"{indent}\t(at {_n(x)} {_n(y)} 0)",
            f"{indent}\t(effects (font (size 1.27 1.27)))",
            f"{indent})",
        ])
    return lines


def _symbol_definition(definition: SymbolDefinition, qualified: bool = True) -> list[str]:
    symbol_id = ("Protel99:" if qualified else "") + _qid(definition.name)
    units = sorted(
        {max(int(item.get("unit", 1)), 0) for item in definition.pins}
        | {max(graphic.unit, 0) for graphic in definition.graphics}
        | {1}
    )
    lines = [
        f"\t\t(symbol {_s(symbol_id)}",
        "\t\t\t(pin_names (offset 0))",
        "\t\t\t(exclude_from_sim no)",
        "\t\t\t(in_bom yes)",
        "\t\t\t(on_board yes)",
        "\t\t\t(duplicate_pin_numbers_are_jumpers no)",
        f'\t\t\t(property "Reference" {_s("U") } (at 0 2.54 0) (effects (font (size 1.0 1.0))))',
        f'\t\t\t(property "Value" {_s(definition.name)} (at 0 -2.54 0) (effects (font (size 1.0 1.0))))',
        '\t\t\t(property "Footprint" "" (at 0 0 0) (hide yes) (effects (font (size 1.27 1.27))))',
        '\t\t\t(property "Datasheet" "" (at 0 0 0) (hide yes) (effects (font (size 1.27 1.27))))',
        f'\t\t\t(property "Description" {_s(definition.description)} (at 0 0 0) (hide yes) (effects (font (size 1.27 1.27))))',
        *[
            f'\t\t\t(property "ProtelField{index}" {_s(value)} (at 0 0 0) (hide yes) (effects (font (size 1.0 1.0))))'
            for index, value in enumerate(definition.fields, 1) if value
        ],
        *[
            f'\t\t\t(property "Footprint{index}" {_s(value)} (at 0 0 0) (hide yes) (effects (font (size 1.0 1.0))))'
            for index, value in enumerate(definition.footprints[1:], 2) if value
        ],
    ]
    styles = [(1, definition.graphics, definition.pins)]
    if definition.demorgan_graphics or definition.demorgan_pins:
        styles.append((2, definition.demorgan_graphics, definition.demorgan_pins))
    elif definition.ieee_graphics or definition.ieee_pins:
        styles.append((2, definition.ieee_graphics, definition.ieee_pins))
    for style, style_graphics, style_pins in styles:
      for unit in units:
        body_id = _qid(definition.name) + f"_{unit}_{style}"
        lines.append(f"\t\t\t(symbol {_s(body_id)}")
        for graphic in style_graphics:
            if graphic.unit == unit:
                lines.extend(_graphic_lines(graphic, "\t\t\t\t"))
        for pin in style_pins or definition.pins:
            if int(pin.get("unit", 1)) != unit:
                continue
            x = float(pin["x"])
            y = float(pin["y"])
            length_units = float(pin["length"])
            orientation = int(pin["orientation"]) % 4
            if orientation == 0:
                x += length_units
                rotation = 180
            elif orientation == 1:
                y += length_units
                rotation = 270
            elif orientation == 2:
                x -= length_units
                rotation = 0
            else:
                y -= length_units
                rotation = 90
            x, y = _pt(x, y)
            length = max(length_units * SCALE, 0.0)
            electrical_types = {
                0: "input", 1: "bidirectional", 2: "output", 3: "open_collector",
                4: "passive", 5: "tri_state", 6: "open_emitter", 7: "power_in",
            }
            electrical_type = electrical_types.get(int(pin.get("electrical", 4)), "passive")
            hidden = " hide" if pin.get("hidden") else ""
            lines.extend([
                f"\t\t\t\t(pin {electrical_type} line (at {_n(x)} {_n(y)} {rotation}) (length {_n(length)}){hidden}",
                f"\t\t\t\t\t(name {_s(pin['name'] if pin.get('hidden') or pin.get('show_name', True) else '')} (effects (font (size 0.85 0.85))))",
                f"\t\t\t\t\t(number {_s(pin['number'])} (effects (font (size 0.85 0.85))))",
                "\t\t\t\t)",
            ])
        lines.append("\t\t\t)")
    lines.append("\t\t)")
    return lines


def _pin_endpoint(pin: dict[str, object]) -> tuple[float, float]:
    x = float(pin["x"]) * SCALE
    y = float(pin["y"]) * SCALE
    length = float(pin["length"]) * SCALE
    orientation = int(pin["orientation"]) % 4
    if orientation == 0:
        x += length
    elif orientation == 1:
        y += length
    elif orientation == 2:
        x -= length
    else:
        y -= length
    return x, y


def _wire(kind: str, points: tuple[tuple[float, float], ...], key: str) -> list[str]:
    coords = " ".join(f"(xy {_n(x * SCALE)} {_n(y * SCALE)})" for x, y in points)
    return [
        f"\t({kind}",
        f"\t\t(pts {coords})",
        f"\t\t(stroke (width {_n(0 if kind != 'bus' else 0.5)}) (type default))",
        f'\t\t(uuid "{_uuid(key)}")',
        "\t)",
    ]


def render_schematic(model: SchematicModel, project_name: str | None = None) -> str:
    project = _qid(project_name or model.source.stem)
    sheet_point = _sheet_transform(model)
    root_uuid = _uuid(f"sheet:{model.source.resolve()}")
    definitions_by_alias: dict[str, SymbolDefinition] = {}
    for definition in model.definitions.values():
        for alias in definition.aliases:
            definitions_by_alias[alias] = definition

    used: dict[str, SymbolDefinition] = {}
    for placement in model.placements:
        definition = definitions_by_alias.get(placement.library_name)
        if definition:
            used[definition.name] = definition
        else:
            synthesized = SymbolDefinition(name=placement.library_name, aliases={placement.library_name})
            used[synthesized.name] = synthesized

    lines = [
        "(kicad_sch",
        "\t(version 20250610)",
        '\t(generator "protel-to-kicad")',
        '\t(generator_version "1.0")',
        f'\t(uuid "{root_uuid}")',
        '\t(paper "A2")',
        "\t(title_block",
        f"\t\t(title {_s(model.title)})",
        "\t)",
        "\t(lib_symbols",
    ]
    for definition in sorted(used.values(), key=lambda item: item.name.lower()):
        lines.extend(_symbol_definition(definition))
    lines.append("\t)")

    for index, points in enumerate(model.wires):
        transformed = tuple(sheet_point(*point) for point in points)
        for segment_index, segment in enumerate(zip(transformed, transformed[1:])):
            lines.extend(_wire("wire", tuple((_x / SCALE, _y / SCALE) for _x, _y in segment), f"wire:{index}:{segment_index}:{segment}"))
    for index, points in enumerate(model.buses):
        transformed = tuple(sheet_point(*point) for point in points)
        for segment_index, segment in enumerate(zip(transformed, transformed[1:])):
            lines.extend(_wire("bus", tuple((_x / SCALE, _y / SCALE) for _x, _y in segment), f"bus:{index}:{segment_index}:{segment}"))
    for index, (start, end) in enumerate(model.bus_entries):
        x, y = sheet_point(*start)
        end_x, end_y = sheet_point(*end)
        dx, dy = end_x - x, end_y - y
        lines.extend([
            "\t(bus_entry",
            f"\t\t(at {_n(x)} {_n(y)}) (size {_n(dx)} {_n(dy)})",
            "\t\t(stroke (width 0.5) (type default))",
            f'\t\t(uuid "{_uuid(f"bus-entry:{index}:{start}:{end}")}")',
            "\t)",
        ])
    for index, (x, y) in enumerate(model.junctions):
        sheet_x, sheet_y = sheet_point(x, y)
        lines.extend([
            "\t(junction",
            f"\t\t(at {_n(sheet_x)} {_n(sheet_y)})",
            "\t\t(diameter 0.8) (color 0 0 0 0)",
            f'\t\t(uuid "{_uuid(f"junction:{index}:{x}:{y}")}")',
            "\t)",
        ])

    for index, (x, y, name, orientation) in enumerate(model.labels):
        sheet_x, sheet_y = sheet_point(x, y)
        lines.extend([
            f"\t(global_label {_s(name)}",
            "\t\t(shape bidirectional)",
            f"\t\t(at {_n(sheet_x)} {_n(sheet_y)} {orientation * 90})",
            "\t\t(effects (font (size 1.27 1.27)) (justify left))",
            f'\t\t(uuid "{_uuid(f"label:{index}:{x}:{y}:{name}")}")',
            "\t)",
        ])
    for index, (x, y, name) in enumerate(model.power_labels):
        sheet_x, sheet_y = sheet_point(x, y)
        lines.extend([
            f"\t(global_label {_s(name)}",
            "\t\t(shape bidirectional)",
            f"\t\t(at {_n(sheet_x)} {_n(sheet_y)} 0)",
            "\t\t(effects (font (size 1.27 1.27)) (justify left))",
            f'\t\t(uuid "{_uuid(f"power:{index}:{x}:{y}:{name}")}")',
            "\t)",
        ])

    for index, placement in enumerate(model.placements):
        definition = definitions_by_alias.get(placement.library_name) or used.get(placement.library_name)
        if not definition:
            continue
        symbol_id = "Protel99:" + _qid(definition.name)
        instance_uuid = _uuid(f"placement:{index}:{model.source.resolve()}:{placement.reference}")
        reference = placement.reference or f"U{index + 1}"
        sheet_x, sheet_y = sheet_point(placement.x, placement.y)
        mirror = " (mirror y)" if placement.mirror_x else ""
        lines.extend([
            "\t(symbol",
            f"\t\t(lib_id {_s(symbol_id)})",
            f"\t\t(at {_n(sheet_x)} {_n(sheet_y)} {placement.rotation * 90}){mirror}",
            f"\t\t(unit {max(placement.unit, 1)})",
            "\t\t(convert 2)" if placement.body_style else "",
            "\t\t(exclude_from_sim no)",
            "\t\t(in_bom yes)",
            "\t\t(on_board yes)",
            "\t\t(dnp no)",
            f'\t\t(uuid "{instance_uuid}")',
            f"\t\t(property \"Reference\" {_s(reference)} (at {_n(sheet_x)} {_n(sheet_y - 2.54)} 0) (effects (font (size 1.27 1.27))))",
            f"\t\t(property \"Value\" {_s(placement.value or placement.library_name)} (at {_n(sheet_x)} {_n(sheet_y + 2.54)} 0) (effects (font (size 1.27 1.27))))",
            f'\t\t(property "Footprint" {_s("Protel99:" + placement.footprint if placement.footprint and ":" not in placement.footprint else placement.footprint)} (at 0 0 0) (hide yes) (effects (font (size 1.27 1.27))))',
            '\t\t(property "Datasheet" "" (at 0 0 0) (hide yes) (effects (font (size 1.27 1.27))))',
        ])
        for pin_index, pin in enumerate(definition.pins):
            if int(pin.get("unit", 1)) not in {0, max(placement.unit, 1)}:
                continue
            lines.extend([
                f"\t\t(pin {_s(pin['number'])}",
                f'\t\t\t(uuid "{_uuid(f"pin:{instance_uuid}:{pin_index}")}")',
                "\t\t)",
            ])
        lines.extend([
            "\t\t(instances",
            f"\t\t\t(project {_s(project)}",
            f'\t\t\t\t(path "/{root_uuid}/{root_uuid}" (reference {_s(reference)}) (unit {max(placement.unit, 1)}))',
            "\t\t\t)",
            "\t\t)",
            "\t)",
        ])

    for sheet_index, link in enumerate(model.sheet_links):
        x, y, width, height, target_file = link.x, link.y, link.width, link.height, link.target
        sheet_x, sheet_y = sheet_point(x, y)
        sheet_width = abs(width * SCALE)
        sheet_height = abs(height * SCALE)
        target = Path(target_file).name
        if target.lower().endswith((".sch", ".schdoc")):
            target = str(Path(target).with_suffix(".kicad_sch"))
        sheet_uuid = _uuid(f"sheet-link:{model.source.resolve()}:{sheet_index}:{target_file}")
        sheet_name = Path(target_file).stem or f"Sheet{sheet_index + 1}"
        lines.extend([
            "\t(sheet",
            f"\t\t(at {_n(sheet_x)} {_n(sheet_y)})",
            f"\t\t(size {_n(sheet_width)} {_n(sheet_height)})",
            "\t\t(exclude_from_sim no) (in_bom yes) (on_board yes) (dnp no)",
            "\t\t(stroke (width 0) (type solid))",
            "\t\t(fill (color 0 0 0 0))",
            f'\t\t(uuid "{sheet_uuid}")',
            f"\t\t(property \"Sheetname\" {_s(sheet_name)} (at {_n(sheet_x)} {_n(sheet_y - 1.0)} 0) (effects (font (size 1.27 1.27))))",
            f"\t\t(property \"Sheetfile\" {_s(target)} (at {_n(sheet_x)} {_n(sheet_y + sheet_height + 1.0)} 0) (effects (font (size 1.27 1.27))))",
            *[
                f"\t\t(pin {_s(name)} {shape}\n"
                f"\t\t\t(at {_n(sheet_point(ex, ey)[0])} {_n(sheet_point(ex, ey)[1])} {side * 90})\n"
                f"\t\t\t(uuid \"{_uuid(f'sheet-entry:{sheet_uuid}:{entry_index}:{name}')}\")\n"
                "\t\t)"
                for entry_index, (name, shape, ex, ey, side) in enumerate(link.entries)
            ],
            "\t\t(instances",
            f"\t\t\t(project {_s(project)}",
            f'\t\t\t\t(path "/{root_uuid}" (page "{sheet_index + 2}"))',
            "\t\t\t)",
            "\t\t)",
            "\t)",
        ])

    if model.explicit_pin_nets:
        label_index = 0
        for placement in model.placements:
            definition = definitions_by_alias.get(placement.library_name)
            if not definition:
                continue
            sheet_x, sheet_y = sheet_point(placement.x, placement.y)
            angle = math.radians(placement.rotation * 90)
            for pin in definition.pins:
                if int(pin.get("unit", 1)) not in {0, max(placement.unit, 1)}:
                    continue
                net = model.explicit_pin_nets.get((placement.reference, str(pin["number"])))
                if not net or net.startswith("Net"):
                    continue
                local_x, local_y = _pin_endpoint(pin)
                if placement.mirror_x:
                    local_x = -local_x
                pin_x = sheet_x + local_x * math.cos(angle) + local_y * math.sin(angle)
                pin_y = sheet_y - local_x * math.sin(angle) + local_y * math.cos(angle)
                net_uuid = _uuid(
                    f"netlist:{model.source.resolve()}:{placement.reference}:{pin['number']}:{net}:{label_index}"
                )
                lines.extend([
                    f"\t(global_label {_s(net)}",
                    "\t\t(shape bidirectional)",
                    f"\t\t(at {_n(pin_x)} {_n(pin_y)} 0)",
                    "\t\t(effects (font (size 0.01 0.01)))",
                    f'\t\t(uuid "{net_uuid}")',
                    "\t)",
                ])
                label_index += 1

    lines.extend(["\t(sheet_instances", f'\t\t(path "/{root_uuid}" (page "1"))', "\t)", ")"])
    return "\n".join(lines) + "\n"


def write_symbol_library(definitions: list[SymbolDefinition], output: Path | str) -> Path:
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "(kicad_symbol_lib",
        "\t(version 20231120)",
        '\t(generator "protel-to-kicad")',
        '\t(generator_version "1.0")',
    ]
    for definition in sorted(definitions, key=lambda item: item.name.lower()):
        lines.extend(_symbol_definition(definition, qualified=False))
    lines.append(")")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def write_symbol_table(libraries: list[tuple[str, Path]], output: Path | str) -> Path:
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = ["(sym_lib_table", "\t(version 7)"]
    for name, library in libraries:
        relative = library.resolve().relative_to(target.parent.resolve()).as_posix()
        lines.append(
            f"\t(lib (name {_s(name)}) (type \"KiCad\") (uri {_s('${KIPRJMOD}/' + relative)}) "
            "(options \"\") (descr \"Imported from Protel 99SE\"))"
        )
    lines.append(")")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def write_footprint_table(library_dir: Path, output: Path | str) -> Path:
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    relative = library_dir.resolve().relative_to(target.parent.resolve()).as_posix()
    target.write_text(
        "(fp_lib_table\n"
        "\t(version 7)\n"
        f"\t(lib (name \"Protel99\") (type \"KiCad\") (uri \"${{KIPRJMOD}}/{relative}\") "
        "(options \"\") (descr \"Imported from Protel 99SE\"))\n"
        ")\n",
        encoding="utf-8",
    )
    return target


def write_schematic(model: SchematicModel, output: Path | str, project_name: str | None = None) -> Path:
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_schematic(model, project_name), encoding="utf-8")
    return target


def write_project(project_file: Path | str, design: dict[str, object] | None = None) -> Path:
    target = Path(project_file)
    target.parent.mkdir(parents=True, exist_ok=True)
    design = design or {}
    rules = dict(design.get("rules", {}))
    net_defaults = dict(design.get("net_defaults", {}))
    default_class = {
        "name": "Default",
        "clearance": net_defaults.get("clearance", 0.0),
        "track_width": net_defaults.get("track_width", 0.25),
        "via_diameter": net_defaults.get("via_diameter", 0.6),
        "via_drill": net_defaults.get("via_drill", 0.3),
        "microvia_diameter": 0.3,
        "microvia_drill": 0.1,
        "diff_pair_gap": 0.25,
        "diff_pair_via_gap": 0.25,
        "diff_pair_width": 0.2,
        "line_style": 0,
        "bus_width": 12,
        "wire_width": 6,
        "priority": 2147483647,
        "pcb_color": "rgba(0, 0, 0, 0.000)",
        "schematic_color": "rgba(0, 0, 0, 0.000)",
        "tuning_profile": "",
    }
    project = {
        "meta": {"filename": target.name, "version": 3},
        "board": {
            "design_settings": {
                "rules": rules,
                "track_widths": sorted({0.0, *([net_defaults["track_width"]] if "track_width" in net_defaults else [])}),
                "via_dimension": {
                    "diameter": net_defaults.get("via_diameter", 0.0),
                    "drill": net_defaults.get("via_drill", 0.0),
                },
            }
        },
        "net_settings": {"classes": [default_class], "meta": {"version": 5}},
        "text_variables": {
            "PROTEL_CUSTOM_RULES": json.dumps(design.get("custom_rules", []), sort_keys=True),
            "PROTEL_POLYGON_COUNT": str(design.get("polygons", 0)),
        },
    }
    target.write_text(json.dumps(project, indent=2) + "\n", encoding="utf-8")
    return target

