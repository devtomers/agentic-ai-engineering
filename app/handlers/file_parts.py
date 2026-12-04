"""Convert uploaded files into ``Part`` objects the model can read.

Every readable file is sent as ``inline_data`` with ``display_name`` set, so
``SaveFilesAsArtifactsPlugin`` stores it as an artifact under its filename
(the plugin only saves ``inline_data`` parts, not plain text parts).

- Text-like files are normalized to UTF-8 ``text/plain`` (Gemini does not accept
  every text MIME type, e.g. ``text/markdown``).
- Word documents (.docx) are converted to plain text (stdlib only, no extra
  dependency) and stored as ``<name>.txt``.
- Formats Gemini reads natively (PDF, images, audio, video) are sent as-is.
- Anything else is treated as text if it is valid UTF-8, otherwise replaced by a
  short notice.
"""

import io
import mimetypes
import zipfile
from xml.etree import ElementTree

from google.genai.types import Blob, Part

_GENERIC_MIMES = ("", "application/octet-stream")

_TEXT_MIME_PREFIXES = (
    "text/",
    "application/json",
    "application/xml",
    "application/javascript",
    "application/x-yaml",
    "application/yaml",
    "application/x-sh",
)

_TEXT_EXTENSIONS = (
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml",
    ".html", ".htm", ".rst", ".log", ".tex", ".py", ".js", ".ts", ".java", ".sql",
)

_NATIVE_MIME_PREFIXES = ("application/pdf", "image/", "audio/", "video/")

_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _resolve_mime(name: str, mime: str) -> str:
    """Prefer the browser-supplied MIME type; fall back to guessing from the filename."""
    if mime and mime not in _GENERIC_MIMES:
        return mime
    guessed, _ = mimetypes.guess_type(name)
    return guessed or "application/octet-stream"


def _decode_text(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _docx_to_text(data: bytes) -> str:
    """Extract paragraph text from a .docx file."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        root = ElementTree.fromstring(zf.read("word/document.xml"))
    paragraphs = []
    for para in root.iter(f"{_W_NS}p"):
        text = "".join(node.text or "" for node in para.iter(f"{_W_NS}t"))
        if text:
            paragraphs.append(text)
    return "\n".join(paragraphs)


def _text_part(name: str, text: str) -> Part:
    """Wrap extracted text as a UTF-8 text/plain file so it is saved as an artifact."""
    return Part(
        inline_data=Blob(mime_type="text/plain", data=text.encode("utf-8"), display_name=name)
    )


def file_to_part(name: str, mime: str, data: bytes) -> Part:
    """Convert one uploaded file into a model-readable ``Part``."""
    mime = _resolve_mime(name, mime)
    lower_name = name.lower()

    if mime.startswith(_TEXT_MIME_PREFIXES) or lower_name.endswith(_TEXT_EXTENSIONS):
        return _text_part(name, _decode_text(data))

    if mime == _DOCX_MIME or lower_name.endswith(".docx"):
        try:
            return _text_part(f"{name}.txt", _docx_to_text(data))
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
            return Part(text=f"[File: {name} – could not be read as a Word document]")

    if mime.startswith(_NATIVE_MIME_PREFIXES):
        return Part(inline_data=Blob(mime_type=mime, data=data, display_name=name))

    # Unknown type: accept it if it is valid UTF-8 text, otherwise tell the model.
    try:
        return _text_part(name, data.decode("utf-8"))
    except UnicodeDecodeError:
        return Part(text=f"[File: {name} – unsupported file type ({mime}), content not readable]")
