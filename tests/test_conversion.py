from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from protel_to_kicad.binary import parse_binary_library
from protel_to_kicad.ddb import read_ddb
from protel_to_kicad.kicad import render_schematic
from protel_to_kicad.pcb import convert_pcb, export_footprint_library
from protel_to_kicad.sch import BINARY_HEADER, parse_schematic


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
