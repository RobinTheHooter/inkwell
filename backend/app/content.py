"""HTML sanitizing and file import (.txt / .md / .docx -> editor HTML)."""

import html
import io
import re
import zipfile
from pathlib import PurePath

import mammoth
import markdown as md
import nh3

# Exactly the formatting the editor toolbar can produce. Anything else is stripped,
# which both prevents stored XSS and keeps imported content editable.
ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "s",
    "h1", "h2", "h3", "ul", "ol", "li", "blockquote", "code", "pre", "hr", "a",
}
ALLOWED_ATTRIBUTES = {"a": {"href"}, "ol": {"start"}}

SUPPORTED_EXTENSIONS = (".txt", ".md", ".markdown", ".docx")


class ImportError_(ValueError):
    """Raised when an uploaded file can't be turned into a document."""


def sanitize_html(raw: str) -> str:
    return nh3.clean(
        raw,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer nofollow",
    ).strip()


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            text = data.decode(encoding)
            if "\x00" not in text:
                return text
        except UnicodeDecodeError:
            continue
    raise ImportError_("File doesn't look like UTF-8 text")


def text_to_html(text: str) -> str:
    """Blank lines separate paragraphs; single newlines become line breaks."""
    blocks = [b for b in text.replace("\r\n", "\n").split("\n\n") if b.strip()]
    return "".join(
        "<p>" + "<br>".join(html.escape(line) for line in block.strip("\n").split("\n")) + "</p>"
        for block in blocks
    )


def file_to_html(filename: str, data: bytes) -> str:
    ext = PurePath(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ImportError_(f"Unsupported file type '{ext or filename}'. Use .txt, .md or .docx")
    if not data:
        raise ImportError_("The file is empty")

    if ext == ".txt":
        raw = text_to_html(_decode_text(data))
    elif ext in (".md", ".markdown"):
        raw = md.markdown(_decode_text(data), extensions=["extra", "sane_lists"])
    else:  # .docx
        if not zipfile.is_zipfile(io.BytesIO(data)):
            raise ImportError_("That .docx file is not a valid Word document")
        try:
            result = mammoth.convert_to_html(io.BytesIO(data))
        except Exception as exc:  # mammoth raises a variety of errors on bad input
            raise ImportError_("Could not read that Word document") from exc
        raw = result.value

    cleaned = sanitize_html(raw)
    if not cleaned:
        raise ImportError_("No readable text was found in the file")
    return cleaned


_BLOCK_BREAK = re.compile(r"<br\s*/?>|</(?:p|h[1-6]|li|blockquote|pre)>", re.I)
_TAG = re.compile(r"<[^>]+>")


def excerpt(content_html: str, title: str = "", limit: int = 160) -> str:
    """Plain-text preview for document cards (skips a leading heading that repeats the title)."""
    text = _TAG.sub("", _BLOCK_BREAK.sub(" ", content_html))
    text = " ".join(html.unescape(text).split())
    if title and text.lower().startswith(title.lower()):
        text = text[len(title):].lstrip(" :-–—")
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


def title_from_filename(filename: str) -> str:
    stem = PurePath(filename).stem.replace("_", " ").replace("-", " ")
    stem = " ".join(stem.split())
    return (stem or "Imported document")[:200]
