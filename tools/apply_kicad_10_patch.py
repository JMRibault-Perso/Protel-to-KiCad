from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[1]
PATCH = REPOSITORY / "patches" / "kicad-10-protel-import-menu.patch"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Apply the Protel 99SE import menu patch to a KiCad 10 source tree."
    )
    parser.add_argument("kicad_source", type=Path, help="Path to a KiCad 10 source checkout")
    parser.add_argument("--dry-run", action="store_true", help="Check whether the patch applies")
    args = parser.parse_args()

    source = args.kicad_source.resolve()
    required = (
        source / "kicad" / "import_project.cpp",
        source / "kicad" / "menubar.cpp",
        source / "kicad" / "kicad_manager_frame.cpp",
    )
    if not all(path.is_file() for path in required):
        parser.error(f"not a KiCad source tree: {source}")

    check = subprocess.run(
        ["git", "apply", "--check", str(PATCH)], cwd=source, text=True, capture_output=True
    )
    if check.returncode != 0:
        print(check.stderr or check.stdout, end="")
        return check.returncode
    if args.dry_run:
        print("Patch applies cleanly.")
        return 0

    apply = subprocess.run(["git", "apply", str(PATCH)], cwd=source)
    if apply.returncode == 0:
        print("Applied the Protel 99SE main-window import menu patch.")
    return apply.returncode


if __name__ == "__main__":
    raise SystemExit(main())
