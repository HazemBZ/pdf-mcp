#!/usr/bin/env python3
"""MCP server for PDF content extraction using PyMuPDF.

Provides fast text extraction, metadata, page-level access, and search
from PDF files. Designed as a local MCP server for OpenCode.

Usage:
    uv run python server.py
    # or
    python server.py
"""

from pathlib import Path

import pymupdf
from mcp.server.fastmcp import FastMCP

mcp = FastMCP(
    "pdf-mcp",
    instructions="Extract text content, metadata, and search inside PDF files",
)


def _resolve_path(path: str) -> Path:
    """Resolve a path string to an absolute Path, expanding ~ and env vars."""
    resolved = Path(path).expanduser().resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"PDF not found: {resolved}")
    if not resolved.is_file():
        raise ValueError(f"Path is not a file: {resolved}")
    return resolved


def _parse_page_spec(pages: str, total: int) -> list[int]:
    """Parse a page range spec like '1,3,5-7' into a list of 0-indexed page numbers.

    Returns all pages if pages == 'all'.
    """
    if pages.strip() == "all":
        return list(range(total))

    result: set[int] = set()
    for part in pages.split(","):
        part = part.strip()
        if "-" in part:
            start_str, end_str = part.split("-", 1)
            start = int(start_str.strip()) - 1  # 1-indexed → 0-indexed
            end = int(end_str.strip()) - 1
            result.update(range(max(0, start), min(total, end + 1)))
        else:
            p = int(part) - 1
            if 0 <= p < total:
                result.add(p)
    return sorted(result)


@mcp.tool()
def read_pdf(path: str) -> str:
    """Extract all text content from a PDF file.

    Args:
        path: Absolute path to the PDF file (supports ~/home shorthand).
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        pages_text: list[str] = []
        for i, page in enumerate(doc):
            text = page.get_text("text").strip()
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
        path: Absolute path to the PDF file (supports ~/home shorthand).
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
        lines = [f"{k}: {v}" for k, v in info.items()]
        return "\n".join(lines)
    finally:
        doc.close()


@mcp.tool()
def pdf_pages(path: str, pages: str = "all") -> str:
    """Extract text from specific pages of a PDF file.

    Args:
        path: Absolute path to the PDF file (supports ~/home shorthand).
        pages: Page selection. Examples: '1' (page 1), '1,3,5' (pages 1,3,5),
               '5-10' (pages 5 through 10), '1,3,5-7' (mixed), 'all' (all pages).
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        selected = _parse_page_spec(pages, doc.page_count)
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
def pdf_search(path: str, query: str) -> str:
    """Search for text within a PDF and return matching pages with context.

    Args:
        path: Absolute path to the PDF file (supports ~/home shorthand).
        query: Text to search for (case-insensitive).
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        matches: list[tuple[int, str]] = []
        for i, page in enumerate(doc):
            text = page.get_text("text")
            if query.lower() in text.lower():
                # Find context around the match
                lines = text.split("\n")
                matched_lines = [ln for ln in lines if query.lower() in ln.lower()]
                context = "\n".join(matched_lines[:10])  # max 10 matching lines
                matches.append((i + 1, context[:2000]))  # truncate context

        if not matches:
            return f"[No matches found for '{query}' in {resolved.name}]"

        results: list[str] = []
        for page_num, ctx in matches:
            results.append(f"--- Page {page_num} ---\n{ctx}")
        return "\n\n".join(results)
    finally:
        doc.close()


@mcp.tool()
def pdf_images(path: str, pages: str = "all") -> str:
    """List embedded images in a PDF file with their dimensions.

    Args:
        path: Absolute path to the PDF file (supports ~/home shorthand).
        pages: Page selection. Examples: '1', '1,3,5', '5-10', 'all'.
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        selected = _parse_page_spec(pages, doc.page_count)
        if not selected:
            return "[No matching pages found]"

        image_info: list[str] = []
        for idx in selected:
            page = doc[idx]
            images = page.get_images(full=True)
            if images:
                image_info.append(f"--- Page {idx + 1} ({len(images)} images) ---")
                for img_idx, img in enumerate(images):
                    xref = img[0]
                    width = img[2]
                    height = img[3]
                    bpc = img[4]
                    colorspace = img[5] if len(img) > 5 else "?"
                    image_info.append(
                        f"  [{img_idx + 1}] xref={xref} "
                        f"{width}x{height}px bpc={bpc} colorspace={colorspace}"
                    )
            else:
                image_info.append(f"--- Page {idx + 1} ---\n(no embedded images)")
        return "\n".join(image_info)
    finally:
        doc.close()


@mcp.tool()
def read_pdf_blocks(path: str, pages: str = "all") -> str:
    """Extract text with bounding box positions for layout-aware parsing.

    Returns text blocks with coordinates (x0, y0, x1, y1), useful for CVs
    and multi-column documents where layout matters.

    Args:
        path: Absolute path to the PDF file (supports ~/home shorthand).
        pages: Page selection. Examples: '1', '1,3,5', '5-10', 'all'.
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        selected = _parse_page_spec(pages, doc.page_count)
        if not selected:
            return "[No matching pages found]"

        output: list[str] = []
        for idx in selected:
            page = doc[idx]
            blocks = page.get_text("dict")["blocks"]
            output.append(f"--- Page {idx + 1} ({len(blocks)} blocks) ---")
            for b in blocks:
                if b["type"] == 0:  # text block
                    x0, y0, x1, y1 = b["bbox"]
                    text = "".join(
                        span["text"]
                        for line in b["lines"]
                        for span in line["spans"]
                    )
                    output.append(f"  [{x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}] {text.strip()[:200]}")
                elif b["type"] == 1:  # image block
                    x0, y0, x1, y1 = b["bbox"]
                    output.append(f"  IMAGE [{x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f}]")
        return "\n".join(output)
    finally:
        doc.close()


@mcp.tool()
def read_pdf_structured(path: str, pages: str = "all") -> str:
    """Extract full document structure with font, size, and position details.

    Returns per-span text with font family, size, weight, and bounding box.
    Useful for detecting headings (bold, large font) vs body text in CVs.

    Args:
        path: Absolute path to the PDF file (supports ~/home shorthand).
        pages: Page selection. Examples: '1', '1,3,5', '5-10', 'all'.
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        selected = _parse_page_spec(pages, doc.page_count)
        if not selected:
            return "[No matching pages found]"

        output: list[str] = []
        for idx in selected:
            page = doc[idx]
            page_dict = page.get_text("dict")
            blocks = page_dict["blocks"]
            output.append(f"--- Page {idx + 1} ---")

            for bi, block in enumerate(blocks):
                if block["type"] != 0:
                    continue
                x0, y0, x1, y1 = block["bbox"]
                output.append(f"  Block {bi}: bbox=({x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f})")
                for li, line in enumerate(block["lines"]):
                    lx0, ly0, lx1, ly1 = line["bbox"]
                    output.append(f"    Line {li}: bbox=({lx0:.0f},{ly0:.0f},{lx1:.0f},{ly1:.0f})")
                    for si, span in enumerate(line["spans"]):
                        text = span["text"]
                        font = span.get("font", "?")
                        size = span.get("size", 0)
                        flags = span.get("flags", 0)
                        weight = "bold" if flags & 16 else "normal"
                        is_italic = "italic" if flags & 2 else ""
                        style = " ".join(filter(None, [weight, is_italic])) or "normal"
                        sx0, sy0, sx1, sy1 = span["bbox"]
                        output.append(
                            f"      Span {si}: font={font} size={size:.1f} "
                            f"style={style} "
                            f"bbox=({sx0:.0f},{sy0:.0f},{sx1:.0f},{sy1:.0f}) "
                            f"text={text[:120]!r}"
                        )
        return "\n".join(output)
    finally:
        doc.close()


@mcp.tool()
def read_pdf_ocr(path: str, language: str = "eng", dpi: int = 300) -> str:
    """Extract text from scanned/image-based PDFs using OCR (Tesseract).

    Requires Tesseract OCR installed system-wide:
      - Arch: sudo pacman -S tesseract tesseract-data-eng
      - Debian/Ubuntu: sudo apt install tesseract-ocr tesseract-ocr-eng

    Args:
        path: Absolute path to the PDF file (supports ~/home shorthand).
        language: OCR language(s). Default 'eng'. Multiple: 'eng+fra'.
        dpi: Rendering DPI for OCR (higher = better, slower). Default 300.
    """
    resolved = _resolve_path(path)
    doc = pymupdf.open(str(resolved))
    try:
        pages_text: list[str] = []
        for i, page in enumerate(doc):
            try:
                tp = page.get_textpage_ocr(dpi=dpi, language=language, full=True)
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


def main() -> None:
    """Entry point for the PDF MCP server."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
