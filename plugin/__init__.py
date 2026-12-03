from __future__ import annotations

import sys
from pathlib import Path

import pcbnew
import wx

PLUGIN_DIR = Path(__file__).resolve().parent
PACKAGE_ROOTS = (PLUGIN_DIR.parent.parent / "src", PLUGIN_DIR, PLUGIN_DIR.parent)
for package_root in PACKAGE_ROOTS:
    if package_root.is_dir() and str(package_root) not in sys.path:
        sys.path.insert(0, str(package_root))

from protel_to_kicad import convert_file


class ProtelToKiCadPlugin(pcbnew.ActionPlugin):
    def defaults(self):
        self.name = "Migrate Protel 99SE project"
        self.category = "Import"
        self.description = "Extract a Protel DDB and convert supported schematics to KiCad 10"
        self.show_toolbar_button = True
        self.icon_file_name = ""

    def Run(self):
        chooser = wx.FileDialog(
            None,
            "Open Protel 99SE project, schematic, PCB, or library",
            wildcard="Protel projects, schematics, PCBs and libraries (*.DDB;*.Sch;*.Pcb;*.Lib)|*.DDB;*.ddb;*.Sch;*.sch;*.Pcb;*.pcb;*.Lib;*.lib|All files|*.*",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        if chooser.ShowModal() != wx.ID_OK:
            chooser.Destroy()
            return
        source = Path(chooser.GetPath())
        chooser.Destroy()

        output = source.parent / f"{source.stem}_kicad"
        try:
            result = convert_file(source, output)
        except Exception as exc:  # The plugin boundary should report conversion failures to the UI.
            wx.MessageBox(f"Conversion failed:\n{exc}", self.name, wx.OK | wx.ICON_ERROR)
            return

        if not result.converted and not result.converted_libraries and not result.converted_pcbs:
            reason = "No schematic could be converted."
            if result.skipped:
                reason += f"\n\nFirst skipped item:\n{result.skipped[0]}"
            wx.MessageBox(
                reason
                + "\n\nThe DDB contents were extracted, including the original schematic files, to:\n"
                + str(result.output_dir / "original")
                + "\n\nReview migration-report.json for every skipped document.",
                self.name,
                wx.OK | wx.ICON_WARNING,
            )
            return

        summary = [
            f"Created: {result.project_file}",
            f"Converted schematics: {len(result.converted)}",
            f"Converted symbol libraries: {len(result.converted_libraries)}",
            f"Converted PCBs: {len(result.converted_pcbs)}",
            f"Preserved/skipped: {len(result.skipped)}",
            "",
            f"Details: {result.output_dir / 'migration-report.json'}",
        ]
        wx.MessageBox("\n".join(summary), self.name, wx.OK | wx.ICON_INFORMATION)
        if wx.MessageBox("Open the generated KiCad project?", self.name, wx.YES_NO | wx.ICON_QUESTION) == wx.YES:
            wx.LaunchDefaultApplication(str(result.project_file))


ProtelToKiCadPlugin().register()
