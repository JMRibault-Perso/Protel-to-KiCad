from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parents[1]
SOURCE = REPOSITORY / "src" / "protel_to_kicad"
PLUGIN_ENTRY = REPOSITORY / "plugin" / "__init__.py"
METADATA = REPOSITORY / "pcm" / "metadata.json"


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a KiCad Plugin and Content Manager archive.")
    parser.add_argument("--output-dir", type=Path, default=REPOSITORY / "dist")
    args = parser.parse_args()

    sys.path.insert(0, str(REPOSITORY / "src"))
    from protel_to_kicad import __version__

    metadata = json.loads(METADATA.read_text(encoding="utf-8"))
    package_version = metadata["versions"][0]["version"]
    if package_version != __version__:
        raise SystemExit(
            f"Version mismatch: package metadata {package_version} != Python package {__version__}"
        )

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / f"protel-to-kicad-{__version__}.zip"
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        plugins = root / "plugins"
        resources = root / "resources"
        plugins.mkdir()
        resources.mkdir()
        shutil.copy2(PLUGIN_ENTRY, plugins / "__init__.py")
        shutil.copytree(
            SOURCE,
            plugins / "protel_to_kicad",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        shutil.copy2(METADATA, root / "metadata.json")
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(path for path in root.rglob("*") if path.is_file()):
                archive.write(file, file.relative_to(root).as_posix())

    print(archive_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
