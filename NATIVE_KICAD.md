# Native KiCad 10 launcher integration

The normal KiCad Python Action Plugin API cannot add entries to the main KiCad window shown in the project manager. This repository therefore also provides a C++ patch for the KiCad 10 source tree.

The patch adds:

**File → Import Non-KiCad Project → Protel 99SE Project...**

The native launcher item:

1. Asks for a `.DDB`, `.Sch`, `.Pcb`, or schematic `.Lib` file.
2. Asks for an output directory.
3. Runs the installed `protel-to-kicad` converter.
4. Opens the generated `.kicad_pro` project in the KiCad project manager.
5. Leaves extracted original files and `migration-report.json` in the output directory.

## Architecture

The menu item, dialogs, process orchestration, and project loading are compiled into KiCad as C++. The existing pure-Python conversion engine remains a separate process. It supports Protel ASCII and binary schematic format 1.2/2.0. This avoids linking the KiCad project manager to the embedded Python runtime while providing the requested native launcher integration.
A fully in-process C++ SCH_IO/PCB_IO importer would be a later architectural step. This menu bridge is sufficient to make the Protel importer a first-class entry in the same UI as Altium, CADSTAR, EAGLE, EasyEDA, PADS, and gEDA.

## Apply to a KiCad 10 fork

Use a checkout of the KiCad `10.0` branch. The patch is based on commit `9e17bddb28b47ed55eca05503b112383a9286fee`.

```powershell
python tools\apply_kicad_10_patch.py C:\src\kicad --dry-run
python tools\apply_kicad_10_patch.py C:\src\kicad
```

Then build KiCad 10 using the normal KiCad Windows, Linux, or macOS build procedure.

The converter is installed separately from this repository:

```powershell
python -m pip install .
```

The patched launcher first uses the executable specified by `PROTEL_TO_KICAD_CLI`, then falls back to `protel-to-kicad` from `PATH`.

For example, if the package was installed in a virtual environment:

```powershell
$env:PROTEL_TO_KICAD_CLI = "C:\venv\Scripts\protel-to-kicad.exe"
```

To make the setting persistent:

```powershell
[Environment]::SetEnvironmentVariable(
    "PROTEL_TO_KICAD_CLI",
    "C:\venv\Scripts\protel-to-kicad.exe",
    "User"
)
```

Restart KiCad after changing the user environment.

## Validation status

- Verified that the patch applies cleanly to the KiCad 10 branch source.
- Verified that the Python converter package installs and its CLI processes real DDB samples.
- Verified generated schematics with KiCad 10's `kicad-cli` ERC loader.
- A complete custom KiCad executable still needs to be built on the target platform.

## Upgrade considerations

The patch updates these KiCad source files:

- `kicad/kicad_id.h`
- `kicad/menubar.cpp`
- `kicad/kicad_manager_frame.cpp`
- `kicad/kicad_manager_frame.h`
- `kicad/import_project.cpp`

Rebase the patch when upgrading to a later KiCad source revision. In particular, check the main project-manager import menu and event table for conflicts.
