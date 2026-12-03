from __future__ import annotations

import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class DdbDocument:
    name: str
    path: Path
    editor: str
    data: bytes
    declared_size: int

    @property
    def extension(self) -> str:
        return Path(self.name).suffix.lower()


@dataclass(frozen=True)
class DdbContents:
    source: Path
    documents: tuple[DdbDocument, ...]
    warnings: tuple[str, ...]


def _load_parser_class():
    vendor = Path(__file__).resolve().parent / "_vendor"
    inserted = False
    if str(vendor) not in sys.path:
        sys.path.insert(0, str(vendor))
        inserted = True
    try:
        from access_parser_c import AccessParser
    finally:
        if inserted:
            sys.path.remove(str(vendor))
    return AccessParser


def _safe_name(name: str, fallback: str) -> str:
    name = name.replace("/", "_").replace("\\", "_")
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name).strip(" .")
    return name or fallback


def _rows(table: dict[str, list[Any]]) -> list[dict[str, Any]]:
    if not table:
        return []
    count = max((len(values) for values in table.values() if isinstance(values, list)), default=0)
    return [
        {column: values[index] if isinstance(values, list) and index < len(values) else "" for column, values in table.items()}
        for index in range(count)
    ]


def read_ddb(path: Path | str) -> DdbContents:
    source = Path(path).resolve()
    if not source.is_file():
        raise FileNotFoundError(f"DDB file not found: {source}")

    AccessParser = _load_parser_class()
    database = AccessParser(str(source))
    items = database.parse_table("Items")
    if not items:
        raise ValueError(f"No Items table found in {source}")

    rows = _rows(items)
    by_id: dict[int, dict[str, Any]] = {}
    for row in rows:
        try:
            by_id[int(row["ID"])] = row
        except (KeyError, TypeError, ValueError):
            continue

    warnings: list[str] = []
    documents: list[DdbDocument] = []

    def parent_parts(item_id: int) -> list[str]:
        parts: list[str] = []
        seen: set[int] = set()
        current = by_id.get(item_id)
        while current and item_id not in seen:
            seen.add(item_id)
            editor = str(current.get("EditorName", ""))
            name = str(current.get("Name", ""))
            if editor == "Folder" and name.lower() not in {"root", "rootparent", "documents"}:
                parts.append(_safe_name(name, "folder"))
            try:
                item_id = int(current.get("ParentID", 0))
            except (TypeError, ValueError):
                break
            current = by_id.get(item_id)
        return list(reversed(parts))

    for row in rows:
        editor = str(row.get("EditorName", ""))
        if editor in {"", "Folder", "Workgroup", "RecycleBin", "Members", "Sessions", "Permissions", "Permission", "Member", "Session"}:
            continue
        raw = row.get("Data", b"")
        if isinstance(raw, str):
            data = raw.encode("latin-1")
        elif isinstance(raw, (bytes, bytearray)):
            data = bytes(raw)
        else:
            data = b""
        try:
            declared_size = int(row.get("Size", len(data)) or 0)
        except (TypeError, ValueError):
            declared_size = len(data)
        name = _safe_name(str(row.get("Name", "")), "document")
        if not data:
            warnings.append(f"{name}: document has no data")
            continue
        if declared_size and len(data) != declared_size:
            warnings.append(f"{name}: extracted {len(data)} bytes, DDB declares {declared_size}")
        try:
            item_id = int(row.get("ID", 0))
            parent_id = int(row.get("ParentID", 0))
        except (TypeError, ValueError):
            item_id = parent_id = 0
        relative_parts = parent_parts(parent_id)
        documents.append(
            DdbDocument(
                name=name,
                path=Path(*relative_parts) / name,
                editor=editor,
                data=data,
                declared_size=declared_size,
            )
        )

    return DdbContents(source=source, documents=tuple(documents), warnings=tuple(warnings))


def extract_ddb(contents: DdbContents, output_dir: Path | str) -> tuple[Path, ...]:
    destination = Path(output_dir).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for document in contents.documents:
        target = destination / document.path
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            stem, suffix = target.stem, target.suffix
            number = 2
            while target.exists():
                target = target.with_name(f"{stem}_{number}{suffix}")
                number += 1
        target.write_bytes(document.data)
        written.append(target)
    return tuple(written)
