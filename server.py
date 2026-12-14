#!/usr/bin/env python3
"""MCP server for PDF content extraction using PyMuPDF.

Provides text extraction, markdown, layout analysis, OCR, metadata,
and search from PDF files. Designed as a local MCP server for OpenCode.

Usage:
    uv run python server.py --allowed-dir /path/to/docs
    uvx --from git+https://github.com/HazemBZ/pdf-mcp pdf-mcp --allowed-dir .
"""

import argparse
import sys
from pathlib import Path

import pymupdf
from mcp.server.fastmcp import FastMCP

# ── sandbox: restrict reads to allowed directories ──────────────────
_ALLOWED_DIRS: list[Path] = []


def _init_sandbox(dirs: list[str]) -> None:
    """Resolve and store allowed directories for path sandboxing."""
    global _ALLOWED_DIRS
    _ALLOWED_DIRS = [Path(d).expanduser().resolve() for d in dirs]


def _resolve_path(path: str) -> Path:
    """Resolve a path and verify it sits inside an allowed directory."""
    resolved = Path(path).expanduser().resolve()
    # Fail closed: no allowed directories means no access. The sandbox check
    # runs before any existence check so denied paths reveal nothing.
    if not any(resolved == d or d in resolved.parents for d in _ALLOWED_DIRS):
        allowed = ", ".join(str(d) for d in _ALLOWED_DIRS) or "(none)"
        raise PermissionError(
            f"Access denied: path is not in allowed directories ({allowed})"
        )
    if not resolved.exists():
        raise FileNotFoundError(f"PDF not found: {resolved}")
    if not resolved.is_file():
        raise ValueError(f"Path is not a file: {resolved}")
    return resolved


# ── helpers ────────────────────────────────────────────────────────

mcp = FastMCP(
    "pdf-mcp",
    instructions="Extract text content, metadata, and search inside PDF files",
)


def _parse_page_spec(pages: str, total: int) -> list[int]:
    """Parse a page range spec like '1,3,5-7' into 0-indexed page numbers."""
    if pages.strip() == "all":
        return list(range(total))

    result: set[int] = set()
    for part in pages.split(","):
        part = part.strip()
        try:
            if "-" in part:
                a, b = part.split("-", 1)
                start = int(a.strip()) - 1
                end = int(b.strip()) - 1
                result.update(range(max(0, start), min(total, end + 1)))
            else:
                p = int(part) - 1
                if 0 <= p < total:
                    result.add(p)
        except ValueError:
            raise ValueError(
                f"Invalid page spec {part!r}: use 'all', '3', '1,3,5' or '5-10'"
            ) from None
    return sorted(result)


def _cap_pages(indices: list[int], max_pages: int | None) -> list[int]:
    """Limit page indices to the first N pages."""
    if max_pages is not None and max_pages >= 0:
        return indices[:max_pages]
    return indices


def _page_to_markdown(page: pymupdf.Page) -> str:
    """Convert a PDF page to clean markdown using font-size heuristics.

    Uses PyMuPDF's block/spans data — no additional dependencies required.
    """
    page_dict = page.get_text("dict")
    lines_out: list[str] = []

    for block in page_dict.get("blocks", []):
        if block["type"] != 0:  # skip image blocks
            continue

        block_lines = block.get("lines", [])
        if not block_lines:
            continue

        # Determine heading level from the first span on the block
        first_span = block_lines[0]["spans"][0]
        font_size = first_span.get("size", 0)
        is_bold = bool(first_span.get("flags", 0) & 16)

        # Concatenate all text in the block (single line)
        text = "".join(
            span["text"]
            for line in block_lines
            for span in line["spans"]
        ).strip()
        if not text:
            continue

        # Heuristic heading detection
        if font_size >= 18 and is_bold:
            lines_out.append(f"# {text}")
        elif font_size >= 14 and is_bold:
            lines_out.append(f"## {text}")
        elif font_size >= 12 and is_bold:
            lines_out.append(f"### {text}")
        elif is_bold:
            lines_out.append(f"**{text}**")
        else:
            lines_out.append(text)

        # Blank line between blocks for paragraph spacing
        lines_out.append("")

    return "\n".join(lines_out).strip()


# ── tools ──────────────────────────────────────────────────────────


@mcp.tool()
def read_pdf(
    path: str,
    format: str = "text",
    max_pages: int | None = None,
    pages: str = "all",
) -> str:
    """Extract content from a PDF file.

    Supports multiple output formats and a page limit to avoid
    overwhelming the LLM context window.

    Args:
        path: Absolute path to the PDF file (supports ~ shorthand).
        format: Output format — 'text' (plain), 'markdown' (headings/bold),
                'blocks' (bounding boxes), 'structured' (full font metadata).
        max_pages: Stop after this many pages (None = all pages).
        pages: Page selection — '1', '1,3,5', '5-10', 'all'.
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        total = doc.page_count
        indices = _cap_pages(_parse_page_spec(pages, total), max_pages)

        if format == "markdown":
            pages: list[str] = []
            for i in indices:
                md = _page_to_markdown(doc[i])
                if md:
                    pages.append(f"--- Page {i + 1} ---\n{md}")
            if not pages:
                return f"[PDF has no extractable text: {resolved.name}]"
            return "\n\n".join(pages)

        elif format == "blocks":
            output: list[str] = []
            for idx in indices:
                page = doc[idx]
                blocks = page.get_text("dict")["blocks"]
                output.append(f"--- Page {idx + 1} ({len(blocks)} blocks) ---")
                for b in blocks:
                    if b["type"] == 0:
                        x0, y0, x1, y1 = b["bbox"]
                        text = "".join(
                            span["text"]
                            for line in b["lines"]
                            for span in line["spans"]
                        )
                        output.append(
                            f"  [{x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}] "
                            f"{text.strip()[:200]}"
                        )
                    elif b["type"] == 1:
                        x0, y0, x1, y1 = b["bbox"]
                        output.append(
                            f"  IMAGE [{x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}]"
                        )
            return "\n".join(output)

        elif format == "structured":
            return _structured_output(doc, indices)

        else:  # plain text (default)
            pages_text: list[str] = []
            for i in indices:
                text = doc[i].get_text("text").strip()
                if text:
                    pages_text.append(f"--- Page {i + 1} ---\n{text}")
            if not pages_text:
                return f"[PDF has no extractable text: {resolved.name}]"
            return "\n\n".join(pages_text)
    finally:
        doc.close()


@mcp.tool()
def pdf_info(path: str) -> str:
    """Get metadata, page count, and file info about a PDF file.

    Args:
        path: Absolute path to the PDF file (supports ~ shorthand).
    """
    resolved = _resolve_path(path)
    stat = resolved.stat()
    doc = pymupdf.open(str(resolved))
    try:
        meta = doc.metadata or {}
        toc = doc.get_toc() or []
        info = {
            "file": resolved.name,
            "path": str(resolved),
            "size_bytes": stat.st_size,
            "size_mb": round(stat.st_size / (1024 * 1024), 2),
            "pages": doc.page_count,
            "title": meta.get("title", "") or "(none)",
            "author": meta.get("author", "") or "(none)",
            "subject": meta.get("subject", "") or "(none)",
            "keywords": meta.get("keywords", "") or "(none)",
            "producer": meta.get("producer", "") or "(none)",
            "creator": meta.get("creator", "") or "(none)",
            "format": meta.get("format", "") or "(none)",
            "table_of_contents_entries": len(toc),
        }
        return "\n".join(f"{k}: {v}" for k, v in info.items())
    finally:
        doc.close()


@mcp.tool()
def pdf_pages(path: str, pages: str = "all", max_pages: int | None = None) -> str:
    """Extract text from specific pages of a PDF file.

    Args:
        path: Absolute path to the PDF file (supports ~ shorthand).
        pages: Page selection — '1', '1,3,5', '5-10', 'all'.
        max_pages: Stop after this many pages (None = all).
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        selected = _cap_pages(_parse_page_spec(pages, doc.page_count), max_pages)
        if not selected:
            return "[No matching pages found]"

        page_texts: list[str] = []
        for idx in selected:
            text = doc[idx].get_text("text").strip()
            if text:
                page_texts.append(f"--- Page {idx + 1} ---\n{text}")
            else:
                page_texts.append(f"--- Page {idx + 1} ---\n(no text content)")
        return "\n\n".join(page_texts)
    finally:
        doc.close()


@mcp.tool()
def pdf_search(
    path: str, query: str, max_pages: int | None = None
) -> str:
    """Search for text within a PDF and return matching pages with context.

    Args:
        path: Absolute path to the PDF file (supports ~ shorthand).
        query: Text to search for (case-insensitive).
        max_pages: Maximum number of matching pages to return (None = all).
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        matches: list[tuple[int, str]] = []
        for i, page in enumerate(doc):
            text = page.get_text("text")
            if query.lower() in text.lower():
                lines = text.split("\n")
                matched_lines = [
                    ln for ln in lines if query.lower() in ln.lower()
                ]
                context = "\n".join(matched_lines[:10])
                matches.append((i + 1, context[:2000]))

        if not matches:
            return f"[No matches found for '{query}' in {resolved.name}]"

        if max_pages is not None:
            matches = matches[:max_pages]

        results = [
            f"--- Page {page_num} ---\n{ctx}" for page_num, ctx in matches
        ]
        return "\n\n".join(results)
    finally:
        doc.close()


@mcp.tool()
def pdf_images(path: str, pages: str = "all", max_pages: int | None = None) -> str:
    """List embedded images in a PDF file with their dimensions.

    Args:
        path: Absolute path to the PDF file (supports ~ shorthand).
        pages: Page selection — '1', '1,3,5', '5-10', 'all'.
        max_pages: Stop after this many pages (None = all).
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        selected = _cap_pages(_parse_page_spec(pages, doc.page_count), max_pages)
        if not selected:
            return "[No matching pages found]"

        image_info: list[str] = []
        for idx in selected:
            page = doc[idx]
            images = page.get_images(full=True)
            if images:
                image_info.append(
                    f"--- Page {idx + 1} ({len(images)} images) ---"
                )
                for img_idx, img in enumerate(images):
                    image_info.append(
                        f"  [{img_idx + 1}] xref={img[0]} "
                        f"{img[2]}x{img[3]}px bpc={img[4]} "
                        f"colorspace={img[5] if len(img) > 5 else '?'}"
                    )
            else:
                image_info.append(f"--- Page {idx + 1} ---\n(no embedded images)")
        return "\n".join(image_info)
    finally:
        doc.close()


# Legacy aliases — delegate to read_pdf with the appropriate format.
@mcp.tool()
def read_pdf_blocks(
    path: str, pages: str = "all", max_pages: int | None = None
) -> str:
    """Extract text with bounding box positions for layout-aware parsing.

    Convenience wrapper around read_pdf(path, format='blocks').

    Args:
        path: Absolute path to the PDF file (supports ~ shorthand).
        pages: Page selection — '1', '1,3,5', '5-10', 'all'.
        max_pages: Stop after this many pages (None = all).
    """
    return read_pdf(path, format="blocks", max_pages=max_pages, pages=pages)


@mcp.tool()
def read_pdf_structured(
    path: str, pages: str = "all", max_pages: int | None = None
) -> str:
    """Extract full document structure with font, size, and position details.

    Convenience wrapper around read_pdf(path, format='structured').

    Args:
        path: Absolute path to the PDF file (supports ~ shorthand).
        pages: Page selection — '1', '1,3,5', '5-10', 'all'.
        max_pages: Stop after this many pages (None = all).
    """
    return read_pdf(path, format="structured", max_pages=max_pages, pages=pages)


@mcp.tool()
def read_pdf_ocr(
    path: str, language: str = "eng", dpi: int = 300, max_pages: int | None = None
) -> str:
    """Extract text from scanned/image-based PDFs using OCR (Tesseract).

    Requires Tesseract system-wide:
      Arch:   sudo pacman -S tesseract tesseract-data-eng
      Debian: sudo apt install tesseract-ocr tesseract-ocr-eng

    Args:
        path: Absolute path to the PDF file (supports ~ shorthand).
        language: OCR language(s). Default 'eng'. Multiple: 'eng+fra'.
        dpi: Rendering DPI for OCR (higher = better, slower). Default 300.
        max_pages: Stop after this many pages (None = all).
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        total = doc.page_count
        indices = _cap_pages(list(range(total)), max_pages)
        pages_text: list[str] = []
        for i in indices:
            try:
                tp = doc[i].get_textpage_ocr(
                    dpi=dpi, language=language, full=True
                )
                text = tp.extractTEXT().strip()
            except RuntimeError as e:
                text = f"[OCR failed: {e}]"
            if text:
                pages_text.append(f"--- Page {i + 1} ---\n{text}")
            else:
                pages_text.append(f"--- Page {i + 1} ---\n(no text detected)")
        return "\n\n".join(pages_text)
    finally:
        doc.close()


# ── shared helper for structured output ────────────────────────────

def _structured_output(doc: pymupdf.Document, indices: list[int]) -> str:
    """Build structured font/span output for the given page indices."""
    output: list[str] = []
    for idx in indices:
        page = doc[idx]
        page_dict = page.get_text("dict")
        blocks = page_dict["blocks"]
        output.append(f"--- Page {idx + 1} ---")

        for bi, block in enumerate(blocks):
            if block["type"] != 0:
                continue
            x0, y0, x1, y1 = block["bbox"]
            output.append(
                f"  Block {bi}: "
                f"bbox=({x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f})"
            )
            for li, line in enumerate(block["lines"]):
                lx0, ly0, lx1, ly1 = line["bbox"]
                output.append(
                    f"    Line {li}: "
                    f"bbox=({lx0:.0f},{ly0:.0f},{lx1:.0f},{ly1:.0f})"
                )
                for si, span in enumerate(line["spans"]):
                    text = span["text"]
                    font = span.get("font", "?")
                    size = span.get("size", 0)
                    flags = span.get("flags", 0)
                    weight = "bold" if flags & 16 else "normal"
                    italic = "italic" if flags & 2 else ""
                    style = " ".join(filter(None, [weight, italic])) or "normal"
                    sx0, sy0, sx1, sy1 = span["bbox"]
                    output.append(
                        f"      Span {si}: font={font} size={size:.1f} "
                        f"style={style} "
                        f"bbox=({sx0:.0f},{sy0:.0f},{sx1:.0f},{sy1:.0f}) "
                        f"text={text[:120]!r}"
                    )
    return "\n".join(output)


# ── entry point ────────────────────────────────────────────────────


def main() -> None:
    """Entry point for the PDF MCP server."""
    parser = argparse.ArgumentParser(
        description="MCP server for PDF content extraction"
    )
    parser.add_argument(
        "--allowed-dir",
        "-d",
        action="append",
        default=[],
        help=(
            "Allow PDF access from this directory (can be repeated). "
            "Defaults to the current working directory."
        ),
    )
    args = parser.parse_args()
    _init_sandbox(args.allowed_dir or ["."])
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
