"""Extracts the text of documents. Used by the Reader agent for attached files and by
ingest.py for the files in people's folders, so both support the same file types.

Every reader returns [(title, text), ...], with one entry per page, slide, sheet or part.
"""
import re

PART_CHARS = 3_000     # Word files have no fixed pages, so they are split into parts


def _read_pdf(path):
    import pymupdf4llm

    pages = pymupdf4llm.to_markdown(path, page_chunks=True)
    return [(f"Page {i}", page["text"]) for i, page in enumerate(pages, start=1)]


def _to_markdown(path):
    from markitdown import MarkItDown

    # Office files are zip files. MarkItDown would read a damaged one as plain text.
    with open(path, "rb") as file:
        start = file.read(4)
    if start != b"PK\x03\x04":
        raise ValueError("the file is damaged or protected with a password")
    return MarkItDown().convert(path).text_content


def _read_pptx(path):
    text = _to_markdown(path)
    # MarkItDown puts "<!-- Slide number: 1 -->" before every slide.
    pieces = re.split(r"<!-- Slide number: (\d+) -->", text)
    return [(f"Slide {n}", body) for n, body in zip(pieces[1::2], pieces[2::2])]


def _read_docx(path):
    text = _to_markdown(path)
    parts, current = [], ""
    for paragraph in text.split("\n\n"):
        if current and len(current) + len(paragraph) > PART_CHARS:
            parts.append(current)
            current = ""
        current += paragraph + "\n\n"
    parts.append(current)
    return [(f"Part {i}", part) for i, part in enumerate(parts, start=1)]


def _read_xlsx(path):
    return [(f"Sheet {name}", table.to_csv(index=False))
            for name, table in load_sheets(path).items()]


def load_sheets(path):
    import pandas as pd

    return pd.read_excel(path, sheet_name=None)     # {sheet name: table}


# The supported file types. To support another one, add its reader here and its unit in
# Agent/Reader/server.py.
READERS = {".pdf": _read_pdf, ".docx": _read_docx, ".pptx": _read_pptx, ".xlsx": _read_xlsx}
