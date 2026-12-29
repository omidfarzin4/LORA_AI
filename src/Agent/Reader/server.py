import re
import sys
from contextlib import redirect_stdout
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastmcp import FastMCP

mcp = FastMCP("Reader Server")

# What one section is called in each file type.
UNITS = {".pdf": "page", ".docx": "part", ".pptx": "slide", ".xlsx": "sheet"}
MAX_CHARS = 12_000     # most text one tool call returns, so the prompt stays small
PART_CHARS = 3_000     # Word files have no fixed pages, so they are split into parts
MAX_ROWS = 50          # most table rows query_table returns


# ---------- extraction ----------
def _read_pdf(path):
    import pymupdf4llm

    pages = pymupdf4llm.to_markdown(path, page_chunks=True)
    return [(f"Page {i}", page["text"]) for i, page in enumerate(pages, start=1)]


def _read_pptx(path):
    from markitdown import MarkItDown

    text = MarkItDown().convert(path).text_content
    # MarkItDown puts "<!-- Slide number: 1 -->" before every slide.
    pieces = re.split(r"<!-- Slide number: (\d+) -->", text)
    return [(f"Slide {n}", body) for n, body in zip(pieces[1::2], pieces[2::2])]


def _read_docx(path):
    from markitdown import MarkItDown

    text = MarkItDown().convert(path).text_content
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
            for name, table in _load_sheets(path).items()]


def _load_sheets(path):
    import pandas as pd

    return pd.read_excel(path, sheet_name=None)     # {sheet name: table}


READERS = {".pdf": _read_pdf, ".docx": _read_docx, ".pptx": _read_pptx, ".xlsx": _read_xlsx}


def _check(file_path):
    path = Path(file_path).expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"File not found: {path}")
    if path.suffix.lower() not in READERS:
        raise ValueError(f"Unsupported file type '{path.suffix}'. Use one of: {', '.join(READERS)}")
    return path


@lru_cache(maxsize=16)
def _extract(path, modified):
    # `modified` is part of the cache key, so an edited file is read again.
    # stdout carries the MCP messages, so anything a library prints goes to stderr.
    with redirect_stdout(sys.stderr):
        sections = READERS[path.suffix.lower()](str(path))
    return [(title, text.strip()) for title, text in sections]


def _sections(file_path):
    path = _check(file_path)
    return path, _extract(path, path.stat().st_mtime_ns)


# ---------- tools ----------
@mcp.tool()
def document_overview(file_path: str) -> dict:
    """Show what is in a document: its type, its length and the start of every section.

    Use this first for a PDF, Word (.docx), PowerPoint (.pptx) or Excel (.xlsx) file, to
    decide which sections to read. file_path is the path of the uploaded file.
    A section is a page (PDF), slide (PowerPoint), sheet (Excel) or part (Word).
    """
    path, sections = _sections(file_path)
    result = {
        "file": path.name,
        "section_type": UNITS[path.suffix.lower()],
        "section_count": len(sections),
        "total_characters": sum(len(text) for _, text in sections),
        "sections": [{"number": i, "title": title, "starts_with": text[:100]}
                     for i, (title, text) in enumerate(sections[:60], start=1)],
    }
    if len(sections) > 60:
        result["note"] = "Only the first 60 sections are listed. Use search_document for the rest."
    empty = [i for i, (_, text) in enumerate(sections, start=1) if not text]
    if empty:
        result["sections_without_text"] = empty[:60]     # blank, or a scanned picture
    return result


@mcp.tool()
def read_document(file_path: str, first_section: int = 1, last_section: int | None = None,
                  start_character: int = 0) -> dict:
    """Read the text of a PDF, Word, PowerPoint or Excel file.

    Use this to summarize a document or to answer questions about its content.
    Reads from first_section to last_section (page, slide, sheet or part numbers, starting
    at 1), or to the end of the file if last_section is not given.
    Long text is cut off. The result then has "continue_with": call this tool again with
    those arguments to read on.
    """
    path, sections = _sections(file_path)
    last = min(last_section or len(sections), len(sections))
    if not 1 <= first_section <= last:
        raise ValueError(f"{path.name} has sections 1 to {len(sections)}.")

    output, room = [], MAX_CHARS
    result = {"file": path.name, "section_count": len(sections), "sections": output}
    for number in range(first_section, last + 1):
        title, text = sections[number - 1]
        start = start_character if number == first_section else 0
        piece = text[start:start + room]
        output.append({"number": number, "title": title,
                       "text": piece or "(no text: blank or a scanned picture)"})
        room -= len(piece)
        if start + len(piece) < len(text):
            result["continue_with"] = {"first_section": number, "last_section": last,
                                       "start_character": start + len(piece)}
            break
        if room <= 0 and number < last:
            result["continue_with"] = {"first_section": number + 1, "last_section": last}
            break
    return result


@mcp.tool()
def search_document(file_path: str, keywords: str, max_results: int = 5) -> dict:
    """Find the passages of a document that contain the given keywords.

    Use this for a specific question about a long document. It matches words, not meaning,
    so give a few important words in the language of the document, without filler words.
    """
    path, sections = _sections(file_path)
    words = set(re.findall(r"\w+", keywords.lower()))
    if not words:
        raise ValueError("Give at least one keyword.")

    matches = []
    for number, (title, text) in enumerate(sections, start=1):
        for start in range(0, len(text), 800):
            passage = text[start:start + 1000]       # 200 characters overlap
            lower = passage.lower()
            found = [word for word in words if word in lower]
            if found:
                score = (len(found), sum(lower.count(word) for word in found))
                matches.append((score, {"section": number, "title": title, "text": passage}))
    matches.sort(key=lambda match: match[0], reverse=True)
    return {"file": path.name, "match_count": len(matches),
            "matches": [match for _, match in matches[:max(1, min(max_results, 10))]]}


@mcp.tool()
def query_table(
    file_path: str,
    sheet: str | None = None,
    operation: Literal["rows", "sum", "mean", "min", "max", "count"] = "rows",
    column: str | None = None,
    group_by: str | None = None,
    filter_column: str | None = None,
    filter_operator: Literal["==", "!=", ">", ">=", "<", "<=", "contains"] = "==",
    filter_value: str | int | float | None = None,
) -> dict:
    """Calculate with, or filter, the rows of an Excel sheet (.xlsx).

    Always use this for totals, averages, minimums, maximums and counts: never calculate
    them yourself from the text. The first row of the sheet must hold the column names.
    - operation="rows": return the matching rows.
    - operation="count": count the matching rows.
    - operation="sum", "mean", "min" or "max": calculate it for `column`.
    group_by gives one result per value of that column. filter_column, filter_operator and
    filter_value keep only the matching rows. The first sheet is used if sheet is not given.
    """
    import pandas as pd

    path = _check(file_path)
    if path.suffix.lower() != ".xlsx":
        raise ValueError("query_table only works with .xlsx files.")
    sheets = _load_sheets(path)
    sheet = sheet or next(iter(sheets))
    if sheet not in sheets:
        raise ValueError(f"No sheet '{sheet}'. Sheets: {list(sheets)}")
    table = sheets[sheet]
    table.columns = [str(name) for name in table.columns]
    for name in (column, group_by, filter_column):
        if name is not None and name not in table.columns:
            raise ValueError(f"No column '{name}'. Columns: {list(table.columns)}")

    if filter_column:
        if filter_value is None:
            raise ValueError("filter_column needs a filter_value.")
        values = table[filter_column]
        if filter_operator == "contains":
            keep = values.astype(str).str.contains(str(filter_value), case=False, regex=False)
        else:
            if pd.api.types.is_numeric_dtype(values):
                filter_value = float(filter_value)
            elif pd.api.types.is_datetime64_any_dtype(values):
                filter_value = pd.Timestamp(filter_value)
            else:
                values, filter_value = values.astype(str), str(filter_value)
            compare = {"==": values.eq, "!=": values.ne, ">": values.gt,
                       ">=": values.ge, "<": values.lt, "<=": values.le}
            keep = compare[filter_operator](filter_value)
        table = table[keep]

    result = {"file": path.name, "sheet": sheet, "matching_rows": len(table)}
    if operation == "rows":
        rows = table
    elif operation == "count":
        if not group_by:
            return result | {"result": len(table)}
        rows = table.groupby(group_by, dropna=False).size().reset_index(name="count")
    else:
        if not column:
            raise ValueError(f"operation='{operation}' needs a column.")
        if not pd.api.types.is_numeric_dtype(table[column]):
            raise ValueError(f"Column '{column}' does not hold only numbers.")
        if not group_by:
            value = table[column].agg(operation)
            return result | {"result": None if pd.isna(value) else float(value)}
        rows = table.groupby(group_by, dropna=False)[column].agg(operation).reset_index()

    if len(rows) > MAX_ROWS:
        result["note"] = f"Only the first {MAX_ROWS} of {len(rows)} rows are shown."
    text = rows.head(MAX_ROWS).to_csv(index=False)
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS]
        result["note"] = "The rows were cut off because they are too long. Use a filter."
    return result | {"result": text}


if __name__ == "__main__":
    print("Starting MCP server..", file=sys.stderr)
    mcp.run()