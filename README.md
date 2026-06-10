# pdf-mcp

MCP server for PDF content extraction. Provides tools to read, search, analyze layout, and OCR PDF files through the [Model Context Protocol](https://modelcontextprotocol.io).

Built with [PyMuPDF](https://pypi.org/project/PyMuPDF/) — fast, single-dependency PDF processing (~180 pages/sec).

## Quick Start

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip

### Install

```bash
pip install pdf-mcp
```

Or run directly with uv (no install):

```bash
uvx pdf-mcp
```

### Run as an MCP server

```bash
python server.py
```

Communicates via stdio using JSON-RPC — compatible with any MCP host (OpenCode, Claude Desktop, etc.).

## Configuration (OpenCode)

Add to your `opencode.jsonc`:

```json
{
  "mcp": {
    "pdf-mcp": {
      "type": "local",
      "command": ["uv", "run", "--directory", "/path/to/pdf-mcp", "server.py"],
      "enabled": true
    }
  }
}
```

Or install from PyPI and use:

```json
{
  "mcp": {
    "pdf-mcp": {
      "type": "local",
      "command": ["uvx", "pdf-mcp"],
      "enabled": true
    }
  }
}
```

## Tools

### `read_pdf` — Full text extraction
Extracts all selectable text from a PDF, page by page.

```
read_pdf path="/path/to/doc.pdf"
```

### `pdf_info` — Metadata & page info
Returns file size, page count, title, author, producer, TOC entries.

```
pdf_info path="/path/to/doc.pdf"
```

### `pdf_pages` — Specific page extraction
Extract specific pages with range syntax.

```
pdf_pages path="/path/to/doc.pdf" pages="1,3,5-7"
```

### `pdf_search` — Text search
Case-insensitive keyword search across the document.

```
pdf_search path="/path/to/doc.pdf" query="contract"
```

### `pdf_images` — List embedded images
Reports image dimensions and positions per page.

```
pdf_images path="/path/to/doc.pdf" pages="1-5"
```

### `read_pdf_blocks` — Layout-aware extraction (for CVs)
Returns text blocks with bounding box coordinates. Use this for multi-column documents like resumes:

```
read_pdf_blocks path="/path/to/cv.pdf"
```

Output separates sidebar (x < 200) from main body (x > 250).

### `read_pdf_structured` — Full document structure
Per-span font family, size, weight, and bounding box — ideal for detecting headings vs body text.

```
read_pdf_structured path="/path/to/cv.pdf"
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
