"""Read text out of an uploaded document (PDF, Word, PowerPoint, TXT/MD). Nothing is saved to disk."""
import io
import os

from .providers import AIError

MAX_BYTES = 5 * 1024 * 1024        # 5 MB
MAX_CHARS = 30000                  # what we keep and send to the AI
ALLOWED = ('.pdf', '.docx', '.pptx', '.txt', '.md')


def _pdf(data):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise AIError('This PDF is password protected.')
    return '\n'.join((p.extract_text() or '') for p in reader.pages)


def _docx(data):
    import docx
    d = docx.Document(io.BytesIO(data))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.append(' | '.join(c.text.strip() for c in row.cells))
    return '\n'.join(parts)


def _pptx(data):
    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    parts = []
    for n, slide in enumerate(prs.slides, 1):
        parts.append(f'--- Slide {n} ---')
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
    return '\n'.join(parts)


def _plain(data):
    return data.decode('utf-8', errors='ignore')


READERS = {'.pdf': _pdf, '.docx': _docx, '.pptx': _pptx, '.txt': _plain, '.md': _plain}


def extract_text(uploaded):
    name = os.path.basename(uploaded.name or 'document')
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED:
        raise AIError('Unsupported file type. Please upload a PDF, Word (.docx), PowerPoint (.pptx), .txt or .md file.')
    if uploaded.size > MAX_BYTES:
        raise AIError('The file is too large. The limit is 5 MB.')
    data = uploaded.read()
    try:
        text = READERS[ext](data)
    except AIError:
        raise
    except Exception:
        raise AIError('Could not read this file. It may be damaged or in an unsupported format.')
    text = '\n'.join(line.rstrip() for line in text.splitlines()).strip()
    if len(text) < 20:
        raise AIError('No readable text found. Scanned documents (pictures of pages) are not supported.')
    return name[:200], text[:MAX_CHARS]