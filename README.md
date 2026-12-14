# pdf-mcp

MCP server for PDF content extraction. Provides tools to read, search, analyze layout, and OCR PDF files through the [Model Context Protocol](https://modelcontextprotocol.io).

![pdf-mcp demo: a real MCP session reading metadata, searching, Markdown, OCR and refusing paths outside the sandbox](docs/demo.gif)

Built with [PyMuPDF](https://pypi.org/project/PyMuPDF/) — fast, single-dependency PDF processing (~180 pages/sec).

## Quick Start

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip

### Install

This project is **not published on PyPI** (the `pdf-mcp` name there belongs to a different project). Install from GitHub:

```bash
pip install git+https://github.com/HazemBZ/pdf-mcp
```

Or run directly with uv (no install):

```bash
uvx --from git+https://github.com/HazemBZ/pdf-mcp pdf-mcp --allowed-dir .
```

### Run as an MCP server

```bash
python server.py --allowed-dir /path/to/documents --allowed-dir .
```

### Tests

```bash
pip install -e ".[test]"
pytest
```

Communicates via stdio using JSON-RPC — compatible with any MCP host (OpenCode, Claude Desktop, etc.).

## Configuration (OpenCode)

Add to your `opencode.jsonc` — include `--allowed-dir` for security:

```json
{
  "mcp": {
    "pdf-mcp": {
      "type": "local",
      "command": ["uv", "run", "--directory", "/path/to/pdf-mcp", "server.py", "--allowed-dir", "/home/user/documents"],
      "enabled": true
    }
  }
}
```

Or run straight from GitHub:

```json
{
  "mcp": {
    "pdf-mcp": {
      "type": "local",
      "command": ["uvx", "--from", "git+https://github.com/HazemBZ/pdf-mcp", "pdf-mcp", "--allowed-dir", "/home/user/documents"],
      "enabled": true
    }
  }
}
```

> **Security**: The `--allowed-dir` flag restricts the server to only access PDFs inside the specified directory(ies). You can repeat it to allow multiple directories. If omitted, access is limited to the current working directory. Paths are resolved first (symlinks and `..` included), so they can't escape the allowed directories.

## Tools

### `read_pdf` — Full content extraction (text, markdown, layout, or structured)

Extracts content from a PDF with four output formats controlled by the `format` parameter.

```
read_pdf path="/path/to/doc.pdf" format="text"
read_pdf path="/path/to/doc.pdf" format="markdown"
read_pdf path="/path/to/doc.pdf" format="blocks"
read_pdf path="/path/to/doc.pdf" format="structured"
```

| Format | Description |
|---|---|
| `text` (default) | Plain text — best for LLM ingestion |
| `markdown` | Rich text with `##` headings and `**bold**` via font-size heuristics |
| `blocks` | Text blocks with bounding box coordinates — layout-aware parsing |
| `structured` | Per-span font, size, weight, and bounding box — document structure analysis |

All read tools also support `max_pages=N` to cap output and avoid overwhelming context windows:

```
read_pdf path="/path/to/large.pdf" format="markdown" max_pages=5
```

> Tip: set `max_pages=10` on large documents to preview before deciding how many pages you need.

### `pdf_info` — Metadata & page info
Returns file size, page count, title, author, producer, TOC entries.

```
pdf_info path="/path/to/doc.pdf"
```

### `pdf_pages` — Specific page extraction
Extract specific pages with range syntax and optional page cap.

```
pdf_pages path="/path/to/doc.pdf" pages="1,3,5-7"
pdf_pages path="/path/to/doc.pdf" pages="5-10" max_pages=3
```

### `pdf_search` — Text search
Case-insensitive keyword search across the document.

```
pdf_search path="/path/to/doc.pdf" query="contract"
pdf_search path="/path/to/doc.pdf" query="python" max_pages=3
```

### `pdf_images` — List embedded images
Reports image dimensions and positions per page.

```
pdf_images path="/path/to/doc.pdf" pages="1-5"
```

### `read_pdf_blocks` — Layout-aware extraction (for CVs)
Convenience wrapper around `read_pdf(path, format="blocks")`. Returns text blocks with bounding box coordinates for multi-column documents:

```
read_pdf_blocks path="/path/to/cv.pdf" max_pages=3
```

### `read_pdf_structured` — Full document structure
Convenience wrapper around `read_pdf(path, format="structured")`. Per-span font, size, weight, and bounding box — ideal for detecting headings vs body text.

```
read_pdf_structured path="/path/to/cv.pdf" max_pages=5
```

### `read_pdf_ocr` — OCR for scanned PDFs
Requires Tesseract installed system-wide:

```bash
# Arch Linux
sudo pacman -S tesseract tesseract-data-eng

# Debian/Ubuntu
sudo apt install tesseract-ocr tesseract-ocr-eng

# macOS
brew install tesseract
```

```
read_pdf_ocr path="/path/to/scanned.pdf" language="eng" dpi=300
```

## Example: CV Analysis

```python
# read_pdf  →  plain text for LLM parsing
# read_pdf_blocks  →  detect sidebar vs main content via x-coordinates
# read_pdf_structured  →  find section headings via bold + font-size
# pdf_search  →  keyword filter (Python, email, github, University)
```

## License

MIT
