# pdf-mcp Improvements

## High Priority

- [ ] **Markdown output** — Add `read_pdf format="markdown"` via `pymupdf4llm`
      Preserves tables, headings, lists — much better for LLM consumption than raw text.

- [ ] **Max pages guard** — Add `max_pages=N` parameter to all read tools
      Prevents 300-page PDFs from blowing through the LLM's context window.

- [ ] **Path sandboxing** — Restrict `path` to a configured allowed directory
      Prevents `read_pdf path="/etc/shadow"` from a malicious MCP client.

## Medium Priority

- [ ] **Consolidate tools** — Merge `read_pdf` / `read_pdf_blocks` / `read_pdf_structured` into
      a single `read_pdf(path, format="text"|"blocks"|"structured"|"markdown")`
      Cleaner API surface, same functionality.

- [ ] **URL support** — Accept `read_pdf(url="https://...")` with auto-download
      Useful for reading PDFs from the web without downloading manually.

- [ ] **Auto-detect OCR need** — Check if text extraction returns empty, then
      suggest OCR only when needed instead of requiring Tesseract upfront.

## Low Priority / Nice to Have

- [ ] **Structured CV extraction** — `read_cv(path)` that auto-detects sections
      (Experience, Education, Skills, Contact) using block position + font heuristics.

- [ ] **Table extraction** — Expose PyMuPDF's table detection as a tool

- [ ] **JSON output format** — Return machine-parseable JSON for programmatic use

- [ ] **Secure file picker** — Query workspace files instead of raw path input
