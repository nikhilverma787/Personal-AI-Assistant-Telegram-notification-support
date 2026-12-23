"""Document text extraction and recursive overlap-aware chunking utilities."""

from __future__ import annotations

import re
import zlib
from contextlib import suppress
from pathlib import Path

from app.core.exceptions import ValidationError

MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MiB text/document safety limit
_MAX_DECOMPRESSED_STREAM_BYTES = 1 * 1024 * 1024  # 1 MiB per PDF stream
_MAX_TOTAL_EXTRACTED_BYTES = 5 * 1024 * 1024  # 5 MiB cumulative PDF extraction cap


def chunk_text(
    text: str,
    *,
    max_chars: int = 1000,
    overlap_chars: int = 160,
) -> list[str]:
    """Split text recursively on paragraphs, lines, and sentences with overlap."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", cleaned) if p.strip()]
    chunks: list[str] = []
    current = ""

    def _flush(buf: str) -> None:
        stripped = buf.strip()
        if stripped:
            chunks.append(stripped)

    for para in paragraphs:
        if len(para) > max_chars:
            if current:
                _flush(current)
                current = ""
            # Split long paragraph by sentences or hard window
            sentences = re.split(r"(?<=[.!?])\s+|\n", para)
            sub = ""
            for sent in sentences:
                sent = sent.strip()
                if not sent:
                    continue
                if len(sent) > max_chars:
                    if sub:
                        _flush(sub)
                        sub = ""
                    step = max(1, max_chars - overlap_chars)
                    for start in range(0, len(sent), step):
                        _flush(sent[start : start + max_chars])
                elif not sub:
                    sub = sent
                elif len(sub) + 1 + len(sent) <= max_chars:
                    sub = f"{sub} {sent}"
                else:
                    _flush(sub)
                    tail = sub[-overlap_chars:] if overlap_chars > 0 else ""
                    sub = (
                        f"{tail} {sent}".strip() if len(tail) + 1 + len(sent) <= max_chars else sent
                    )
            if sub:
                _flush(sub)
            continue

        if not current:
            current = para
        elif len(current) + 2 + len(para) <= max_chars:
            current = f"{current}\n\n{para}"
        else:
            _flush(current)
            tail = current[-overlap_chars:].strip() if overlap_chars > 0 else ""
            current = (
                f"{tail}\n\n{para}".strip()
                if tail and len(tail) + 2 + len(para) <= max_chars
                else para
            )

    if current:
        _flush(current)

    return chunks


def _extract_pdf_text(raw_bytes: bytes) -> str:
    """Best-effort pure-Python PDF text extraction for uncompressed or FlateDecode streams."""
    parts: list[str] = []
    total_bytes = 0
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw_bytes, flags=re.DOTALL):
        if total_bytes >= _MAX_TOTAL_EXTRACTED_BYTES:
            break
        stream_data = match.group(1)
        decoded = stream_data[:_MAX_DECOMPRESSED_STREAM_BYTES]
        with suppress(zlib.error):
            decompressor = zlib.decompressobj()
            decoded = decompressor.decompress(
                stream_data, max_length=_MAX_DECOMPRESSED_STREAM_BYTES
            )
        total_bytes += len(decoded)
        text_ops = re.findall(rb"\(([^()]{1,400})\)\s*Tj", decoded)
        for op in text_ops:
            candidate = op.decode("latin-1", errors="ignore").strip()
            if candidate:
                parts.append(candidate)
    extracted = " ".join(parts).strip()
    if not extracted:
        raise ValidationError(
            "Could not extract readable text from this PDF. Please upload .txt, .md, or paste text."
        )
    return extracted


def extract_text_from_upload(
    *,
    filename: str,
    raw_bytes: bytes,
) -> tuple[str, str]:
    """Decode uploaded bytes into (source_type, extracted_text)."""
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise ValidationError("Uploaded document exceeds the 2 MiB size limit.")
    if not raw_bytes:
        raise ValidationError("Uploaded file is empty.")

    ext = Path(filename).suffix.lower()
    source_map = {
        ".txt": "text",
        ".md": "markdown",
        ".markdown": "markdown",
        ".json": "json",
        ".csv": "csv",
        ".pdf": "pdf",
    }
    source_type = source_map.get(ext)
    if source_type is None:
        raise ValidationError(
            "Unsupported file type. Supported formats: .txt, .md, .csv, .json, .pdf."
        )

    if source_type == "pdf":
        return source_type, _extract_pdf_text(raw_bytes)

    try:
        text = raw_bytes.decode("utf-8").strip()
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1", errors="ignore").strip()

    if not text:
        raise ValidationError("Uploaded file contains no readable text.")
    return source_type, text
