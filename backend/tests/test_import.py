"""File upload -> new document."""

import io
import zipfile


def make_docx(paragraphs: list[tuple[str, str | None]]) -> bytes:
    """Build a minimal valid .docx. Each item is (text, style) e.g. ("Title", "Heading1")."""
    body = ""
    for text, style in paragraphs:
        ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        body += f"<w:p>{ppr}<w:r><w:t>{text}</w:t></w:r></w:p>"
    files = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>"
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
            'Target="word/document.xml"/></Relationships>'
        ),
        "word/document.xml": (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body>{body}</w:body></w:document>"
        ),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, xml in files.items():
            z.writestr(name, xml)
    return buf.getvalue()


def upload(client, headers, filename, data, mime="application/octet-stream"):
    return client.post("/api/documents/import", files={"file": (filename, data, mime)}, headers=headers)


def test_import_markdown_preserves_structure(client, alice):
    md = b"# Launch plan\n\nSome **bold** and *italic* text.\n\n- one\n- two\n\n1. first\n2. second\n"
    res = upload(client, alice, "launch_plan.md", md)
    assert res.status_code == 201, res.text
    doc = res.json()
    assert doc["title"] == "launch plan"
    assert doc["source_filename"] == "launch_plan.md"
    assert "<h1>Launch plan</h1>" in doc["content"]
    assert "<strong>bold</strong>" in doc["content"]
    assert "<ul>" in doc["content"] and "<ol>" in doc["content"]
    # It's a normal document the uploader owns.
    owned = client.get("/api/documents", headers=alice).json()["owned"]
    assert any(d["id"] == doc["id"] for d in owned)


def test_import_text_escapes_html(client, alice):
    res = upload(client, alice, "notes.txt", b"Line one\nline two\n\n<script>alert(1)</script>")
    assert res.status_code == 201
    content = res.json()["content"]
    assert content.startswith("<p>Line one<br>line two</p>")
    assert "<script>" not in content
    assert "&lt;script&gt;" in content


def test_import_docx(client, alice):
    data = make_docx([("Quarterly review", "Heading1"), ("Revenue grew.", None)])
    res = upload(client, alice, "review.docx", data)
    assert res.status_code == 201, res.text
    assert "<h1>Quarterly review</h1>" in res.json()["content"]
    assert "<p>Revenue grew.</p>" in res.json()["content"]


def test_import_rejects_bad_files(client, alice):
    assert upload(client, alice, "photo.png", b"\x89PNG....").status_code == 400
    assert upload(client, alice, "empty.txt", b"").status_code == 400
    assert upload(client, alice, "fake.docx", b"not a zip").status_code == 400
    big = b"a" * (2 * 1024 * 1024 + 1)
    assert upload(client, alice, "big.txt", big).status_code == 413
