import asyncio, sys
from pathlib import Path

import pymupdf
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import server  # noqa: E402


@pytest.fixture(scope="module")
def pdf(tmp_path_factory):
    d = tmp_path_factory.mktemp("docs")
    p = d / "sample.pdf"
    doc = pymupdf.open()
    for n in range(1, 6):
        page = doc.new_page()
        page.insert_text((72, 80), f"Chapter {n}", fontsize=22, fontname="hebo")
        page.insert_text((72, 120), f"Body text of page {n}. Needle{n}", fontsize=11)
    doc.set_metadata({"title": "Sample", "author": "Tester"})
    doc.save(p)
    return p


@pytest.fixture(autouse=True)
def open_sandbox(pdf):
    server._init_sandbox([str(pdf.parent)])
    yield
    server._init_sandbox([])


def test_read_text(pdf):
    out = server.read_pdf(str(pdf))
    assert "Page 1" in out and "Needle5" in out


def test_max_pages(pdf):
    out = server.read_pdf(str(pdf), max_pages=2)
    assert "Needle2" in out and "Needle3" not in out


def test_markdown_headings(pdf):
    out = server.read_pdf(str(pdf), format="markdown", max_pages=1)
    assert "# Chapter 1" in out


def test_blocks_and_structured(pdf):
    assert "blocks" in server.read_pdf(str(pdf), format="blocks", max_pages=1)
    assert "font=" in server.read_pdf(str(pdf), format="structured", max_pages=1)


def test_info(pdf):
    out = server.pdf_info(str(pdf))
    assert "pages: 5" in out and "title: Sample" in out


def test_pages_spec(pdf):
    out = server.pdf_pages(str(pdf), pages="2,4-5")
    assert "Needle2" in out and "Needle4" in out and "Needle1" not in out


def test_search(pdf):
    assert "Page 3" in server.pdf_search(str(pdf), "needle3")
    assert "No matches" in server.pdf_search(str(pdf), "zzz")


def test_images(pdf):
    assert "no embedded images" in server.pdf_images(str(pdf), max_pages=1)


def test_read_pdf_pages_arg(pdf):
    out = server.read_pdf(str(pdf), pages="3-4")
    assert "Needle3" in out and "Needle4" in out and "Needle2" not in out


def test_sandbox_blocks_outside(pdf, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    server._init_sandbox([str(other)])
    with pytest.raises(PermissionError):
        server.read_pdf(str(pdf))


def test_sandbox_allows_inside(pdf):
    server._init_sandbox([str(pdf.parent)])
    assert "Needle1" in server.read_pdf(str(pdf), max_pages=1)


def test_sandbox_symlink_escape(pdf, tmp_path):
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    (allowed / "link.pdf").symlink_to(pdf)
    server._init_sandbox([str(allowed)])
    with pytest.raises(PermissionError):
        server.read_pdf(str(allowed / "link.pdf"))


def test_sandbox_dotdot(pdf, tmp_path):
    allowed = tmp_path / "a"
    allowed.mkdir()
    server._init_sandbox([str(allowed)])
    with pytest.raises(PermissionError):
        import os
        server.read_pdf(os.path.join(str(allowed), os.path.relpath(str(pdf), str(allowed))))


def test_missing_file(pdf):
    with pytest.raises(FileNotFoundError):
        server.read_pdf(str(pdf.parent / "nonexistent.pdf"))


def test_non_pdf_file(pdf):
    f = pdf.parent / "x.pdf"
    f.write_text("not a pdf")
    with pytest.raises(Exception):
        server.read_pdf(str(f))


def test_wrapper_respects_pages(pdf):
    """read_pdf_blocks(pages=...) should honour the pages argument."""
    out = server.read_pdf_blocks(str(pdf), pages="2")
    assert "Page 2" in out and "Page 1 " not in out


def test_bad_page_spec(pdf):
    """Malformed page spec gives a clear message."""
    with pytest.raises(ValueError, match="Invalid page spec"):
        server.pdf_pages(str(pdf), pages="abc")


def test_empty_sandbox_denies_everything(pdf):
    """No allowed directories means no access (fail closed)."""
    server._init_sandbox([])
    with pytest.raises(PermissionError):
        server.read_pdf(str(pdf))


def test_denied_path_does_not_reveal_existence(pdf):
    with pytest.raises(PermissionError):
        server.read_pdf("/etc/passwd")
    with pytest.raises(PermissionError):
        server.read_pdf("/etc/definitely-not-here")


# --- real MCP protocol round trip over stdio ---
def test_stdio_protocol(pdf):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def run():
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(REPO / "server.py"), "--allowed-dir", str(pdf.parent)],
        )
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = {t.name for t in (await s.list_tools()).tools}
                res = await s.call_tool("pdf_info", {"path": str(pdf)})
                denied = await s.call_tool("pdf_info", {"path": "/etc/passwd"})
                return tools, res, denied

    tools, res, denied = asyncio.run(run())
    assert {"read_pdf", "pdf_info", "pdf_pages", "pdf_search", "pdf_images",
            "read_pdf_ocr", "read_pdf_blocks", "read_pdf_structured"} <= tools
    assert "pages: 5" in res.content[0].text
    assert denied.isError
