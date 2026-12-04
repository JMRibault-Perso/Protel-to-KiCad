from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from protel_to_kicad.binary import parse_binary_library
from protel_to_kicad.binary_primitive import KicadString
from protel_to_kicad.ddb import read_ddb
from protel_to_kicad.kicad import _graphic_lines, render_schematic, write_symbol_library
from protel_to_kicad.pcb import convert_pcb, export_footprint_library
from protel_to_kicad.sch import BINARY_HEADER, Graphic, parse_schematic


ASCII_SCHEMATIC = """Protel for Windows - Schematic Capture Ascii File Version 1.2 - 2.0
1
[Font_Table]
1
EndFont
Library
1
 Component
  1
  1

  RESISTOR
  R?
  RESISTOR
  Part
   20 40
   Rectangle 0 -40 20 0 0 128 16711680 0 1
   Pin 0 0 4 0 1 0 20 0 -10 2 0 'A' '1'
   Pin 0 0 4 0 1 0 20 20 -10 0 0 'B' '2'
  EndNormalPart
  EndDeMorganPart
  EndIEEEPart
 EndComponent
EndLibrary
Sheet
 0 7 0 1 0 0 16777215 1 5 0 10 2000 1500 0
 Wire 1 8388608 0 2 100 100 120 100
 Part 100 120 0 0 0 0 1 1 0 0 'RESISTOR' 'R0805'
 Designator 100 120 0 8388608 1 0 0 'R1'
 PartType 100 120 0 8388608 1 0 0 '10k'
 NetLabel 100 100 0 128 1 0 'IN'
EndSheet
"""

GATE_SCHEMATIC = """Protel for Windows - Schematic Capture Ascii File Version 1.2 - 2.0
1
[Font_Table]
1
EndFont
Library
1
 Component
  1
  1

  GATE2
  U?
  GATE2
  Part
   20 40
   Pin 0 0 0 0 0 1 20 0 -10 2 0 '' '1'
   Pin 0 0 2 0 1 1 20 40 -20 0 0 'O\\E\\' '3'
   Line 0 -5 0 -35 1 0 16711680 0
   Line 0 -35 25 -35 1 0 16711680 0
   Line 0 -5 25 -5 1 0 16711680 0
   EllipticalArc 25 -20 15 15 1 270.000 90.000 16711680 0
  EndNormalPart
  EndDeMorganPart
   Polygon 0 11599871 11599871 1 0 4 0 5 50 5 50 -35 0 -35
   Pin 0 0 0 0 0 1 30 0 -10 2 0 '' '1'
   Pin 0 0 2 0 1 1 30 50 -20 0 0 'O\\E\\' '3'
   Line 0 5 50 5 0 0 128 0
  EndIEEEPart
 EndComponent
EndLibrary
Sheet
 0 7 0 1 0 0 16777215 1 5 0 10 2000 1500 0
 Part 100 120 0 0 0 0 1 1 0 0 'GATE2' 'DIP14'
 Designator 100 120 0 8388608 1 0 0 'U1'
 NetLabel 100 100 0 128 1 0 'I\\O\\R\\'
EndSheet
"""


class SchematicConversionTests(unittest.TestCase):
    def test_parses_ascii_schematic_and_renders_kicad(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "fixture.sch"
            source.write_text(ASCII_SCHEMATIC, encoding="cp1252")
            model = parse_schematic(source)
            output = render_schematic(model, "fixture")

        self.assertEqual(len(model.definitions), 1)
        self.assertEqual(model.placements[0].reference, "R1")
        self.assertEqual(model.placements[0].value, "10k")
        self.assertEqual(model.labels[0][2], "IN")
        self.assertIn("(kicad_sch", output)
        self.assertIn('(lib_id "Protel99:RESISTOR")', output)
        self.assertIn('(wire', output)
        self.assertIn('(pin passive line (at -5.08 -2.54 0)', output)
        self.assertIn('(mirror y)', output) if model.placements[0].mirror_x else self.assertNotIn('(mirror y)', output)

    def test_overline_pin_and_net_label_text_convert_to_kicad_markup(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "gate.sch"
            source.write_text(GATE_SCHEMATIC, encoding="cp1252")
            model = parse_schematic(source)
            output = render_schematic(model, "gate")

        # Consecutive overlined characters must render as a single continuous
        # overbar, not one ~{...} segment per character.
        self.assertEqual(model.labels[0][2], "~{IOR}")
        definition = model.definitions["GATE2"]
        self.assertEqual(next(pin["name"] for pin in definition.pins if pin["number"] == "3"), "~{OE}")
        self.assertIn('(name "~{OE}"', output)
        self.assertIn('(global_label "~{IOR}"', output)

    def test_kicad_string_groups_consecutive_overlined_characters(self):
        # Each Protel character is marked overlined by a trailing backslash.
        # Consecutive overlined runs must collapse into one ~{...} block so
        # the rendered overbar is continuous, matching e.g. MEMACC/IOR.
        self.assertEqual(KicadString("M\\E\\M\\A\\C\\C\\"), "~{MEMACC}")
        self.assertEqual(KicadString("I\\O\\R\\"), "~{IOR}")
        # A run that only covers part of the text keeps the plain characters
        # outside the overlined block, including dual-meaning pins where only
        # one function (e.g. the active-low half) is overlined.
        self.assertEqual(KicadString("R/W\\L"), "R/~{W}L")
        self.assertEqual(KicadString("C\\E\\/RE"), "~{CE}/RE")
        self.assertEqual(KicadString("C\\E\\/R\\E\\"), "~{CE}/~{RE}")
        self.assertEqual(KicadString("PLAIN"), "PLAIN")

    def test_partial_overline_pin_name_converts_in_standalone_library_output(self):
        # Dual-meaning pins (e.g. a RAM's R/W\L) must render with only the
        # overlined portion barred, and this must hold for a standalone
        # .kicad_sym library write, not just schematics embedding the symbol.
        library_source = """Protel for Windows - Schematic Capture Ascii File Version 1.2 - 2.0
1
[Font_Table]
1
EndFont
Library
1
 Component
  1
  1

  DUALPIN
  U?
  DUALPIN
  Part
   20 40
   Pin 0 0 0 0 1 1 20 0 -10 2 0 'R/W\\L' '1'
  EndNormalPart
  EndDeMorganPart
  EndIEEEPart
 EndComponent
EndLibrary
"""
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "dualpin.sch"
            source.write_text(library_source, encoding="cp1252")
            model = parse_schematic(source)

            definition = model.definitions["DUALPIN"]
            self.assertEqual(definition.pins[0]["name"], "R/~{W}L")

            library_output = Path(temp) / "dualpin.kicad_sym"
            write_symbol_library(list(model.definitions.values()), library_output)
            library_text = library_output.read_text(encoding="utf-8")

        self.assertIn('(name "R/~{W}L"', library_text)

    def test_ieee_section_graphics_route_to_alternate_body_not_header(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "gate.sch"
            source.write_text(GATE_SCHEMATIC, encoding="cp1252")
            model = parse_schematic(source)

        # The symbol name must not be hijacked by the trailing "Line" primitive
        # that follows EndDeMorganPart (a real-world ASCII parser regression).
        self.assertIn("GATE2", model.definitions)
        definition = model.definitions["GATE2"]
        self.assertEqual(len(definition.graphics), 4)
        self.assertEqual(len(definition.ieee_graphics), 2)
        self.assertEqual(len(definition.ieee_pins), 2)
        arc = next(graphic for graphic in definition.graphics if graphic.kind == "arc")
        # The arc radius must be scaled consistently with its center point so the
        # rendered curve meets the straight edges it is supposed to connect to.
        rendered_arc = "\n".join(_graphic_lines(arc, ""))
        self.assertIn("(xy 6.35 -8.89)", rendered_arc)
        self.assertIn("(xy 6.35 -1.27)", rendered_arc)

    def test_noncircular_arc_uses_separate_x_and_y_radii(self):
        # 74LS32-style OR-gate tip arc: rx != ry. Using the same radius for both
        # axes (or scaling it incorrectly) makes the curve miss the straight edge
        # it must meet exactly at (19, -5) raw units -> (4.826, -1.27) mm.
        arc = Graphic("arc", [(19, -34)], (24 * 0.254, 29 * 0.254, 33.690, 90.000))
        rendered = "\n".join(_graphic_lines(arc, ""))
        self.assertIn("(xy 4.826 -1.27)", rendered)

    def test_supplied_ddb_can_be_read_when_present(self):
        sample = Path("Samples/PCB Design/4inches base/4IncheBase.ddb")
        if not sample.exists():
            self.skipTest("local sample corpus is not present")
        contents = read_ddb(sample)
        schematics = [document for document in contents.documents if document.editor.lower() == "sch"]
        self.assertGreater(len(schematics), 0)
        self.assertTrue(any(len(document.data) == document.declared_size for document in schematics))

    def test_supplied_binary_schematic_parses_when_present(self):
        sample = Path("Samples/PCB Design/USB DPR/USB DPR.ddb")
        if not sample.exists():
            self.skipTest("local sample corpus is not present")
        contents = read_ddb(sample)
        document = next(
            item for item in contents.documents
            if item.editor.lower() == "sch" and item.data.startswith(BINARY_HEADER)
        )
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / document.name
            source.write_bytes(document.data)
            model = parse_schematic(source)

        self.assertGreater(len(model.definitions), 0)
        self.assertGreater(len(model.placements), 0)
        self.assertGreater(len(model.wires), 0)
        self.assertTrue(any(definition.demorgan_graphics or definition.ieee_graphics for definition in model.definitions.values()))
        multi_unit = next(
            (definition for definition in model.definitions.values() if len({pin["unit"] for pin in definition.pins}) > 1),
            None,
        )
        if multi_unit:
            self.assertTrue(any(int(pin["unit"]) == 0 for pin in multi_unit.pins))

    def test_supplied_binary_symbol_library_parses_when_present(self):
        sample = Path("Samples/PCB Design/USB DPR/USB DPR.ddb")
        if not sample.exists():
            self.skipTest("local sample corpus is not present")
        contents = read_ddb(sample)
        document = next(
            item for item in contents.documents
            if item.editor.lower() == "schlib" and item.name == "D1022826"
        )
        library_name, definitions = parse_binary_library(document.data, Path(document.name))

        self.assertEqual(library_name, "D1022826")
        self.assertGreater(len(definitions), 0)
        # Arc/ellipse graphics must carry their original stroke color instead of
        # silently falling back to KiCad's default outline color.
        self.assertTrue(
            any(
                graphic.stroke_color is not None
                for definition in definitions
                for graphic in definition.graphics
                if graphic.kind in {"arc", "ellipse"}
            )
        )

    def test_supplied_binary_pcb_converts_when_present(self):
        sample = Path("Samples/PCB Design/USB DPR/USB DPR.ddb")
        if not sample.exists():
            self.skipTest("local sample corpus is not present")
        contents = read_ddb(sample)
        document = max(
            (
                item for item in contents.documents
                if item.editor.lower() == "pcb" and item.data[1:].startswith(b"PCB 4.0 Binary File")
            ),
            key=lambda item: len(item.data),
        )
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "board.kicad_pcb"
            stats = convert_pcb(document.data, Path(document.name), output, "board")
            footprint_count = export_footprint_library(output, Path(temp) / "Protel99.pretty")
            self.assertTrue(output.exists())

        self.assertGreater(footprint_count, 0)
        self.assertGreater(stats["tracks"], 0)
        self.assertGreater(stats["footprints"], 0)


if __name__ == "__main__":
    unittest.main()
