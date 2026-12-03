from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parent
DEFAULT_PLUGIN_ROOT = Path(os.environ.get("APPDATA", Path.home())) / "kicad" / "10.0" / "scripting" / "plugins"


def main() -> int:
    parser = argparse.ArgumentParser(description="Install the Protel 99SE importer into KiCad 10.")
    parser.add_argument("--plugin-root", type=Path, default=DEFAULT_PLUGIN_ROOT)
    args = parser.parse_args()

    root = args.plugin_root.expanduser().resolve()
    package_target = root / "protel_to_kicad"
    plugin_target = root / "protel99e_importer"
    root.mkdir(parents=True, exist_ok=True)
    for target in (package_target, plugin_target):
        if target.exists():
            shutil.rmtree(target)
    shutil.copytree(
        REPOSITORY / "src" / "protel_to_kicad",
        package_target,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    plugin_target.mkdir(parents=True)
    shutil.copy2(REPOSITORY / "plugin" / "__init__.py", plugin_target / "__init__.py")
    print(f"Installed Protel 99SE importer into {plugin_target}")
    print("Restart KiCad, then open PCB Editor > Tools > External Plugins.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
