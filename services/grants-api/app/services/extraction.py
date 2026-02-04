import csv
import io
from dataclasses import dataclass
from typing import Any


@dataclass
class ExtractionResult:
    text: str | None
    data: dict[str, Any] | None


def extract_document_bytes(filename: str, mime_type: str, file_bytes: bytes) -> ExtractionResult:
    """Lightweight extraction without external dependencies.

    Handles text, CSV, and JSON-ish files. PDF/Office docs return a placeholder
    so the pipeline can continue and be upgraded later.
    """
    name = filename.lower()
    mime = (mime_type or "").lower()

    if mime.startswith("text/") or name.endswith(".txt"):
        text = _safe_decode(file_bytes)
        return ExtractionResult(text=text, data=None)

    if "csv" in mime or name.endswith(".csv"):
        text = _safe_decode(file_bytes)
        rows, columns = _parse_csv(text)
        return ExtractionResult(text=text, data={"columns": columns, "rows": rows})

    if "json" in mime or name.endswith(".json"):
        text = _safe_decode(file_bytes)
        return ExtractionResult(text=text, data={"raw": text})

    # Placeholder for PDF/Docx/Images
    return ExtractionResult(text=None, data={"note": "binary extraction pending"})


def _safe_decode(file_bytes: bytes, limit: int = 200000) -> str:
    snippet = file_bytes[:limit]
    return snippet.decode("utf-8", errors="ignore")


def _parse_csv(text: str, max_rows: int = 200) -> tuple[list[dict[str, str]], list[str]]:
    reader = csv.DictReader(io.StringIO(text))
    columns = reader.fieldnames or []
    rows: list[dict[str, str]] = []
    for i, row in enumerate(reader):
        if i >= max_rows:
            break
        rows.append({k: (v or "").strip() for k, v in row.items()})
    return rows, columns
