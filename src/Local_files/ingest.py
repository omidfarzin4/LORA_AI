"""Sync a user's PDF, Word, PowerPoint and Excel files (everything under the user's root directory), or those of the
shared library, into the shared Local_files database. Only new or edited files are
re-embedded.

    python -m Local_files.ingest <username>          # incremental sync
    python -m Local_files.ingest <username> --full   # wipe this user's files and rebuild
    python -m Local_files.ingest --library [--full]  # the same for the shared library
"""

import os
import re
import sys
from pathlib import Path

import chromadb
import pymupdf

import config
from llm import embed
from Local_files import library
from Local_files.documents import READERS, load_sheets
from Users.users import get_user

_chroma = chromadb.PersistentClient(path=config.Local_files_DB["path"])
collection = _chroma.get_or_create_collection(
    config.Local_files_DB["name"], metadata={"hnsw:space": "cosine"}
)

MAX_SHEET_ROWS = 2_000     # rows per Excel sheet; long measurement tables would take hours
HEADER_CHARS = 500         # most text of the column names that is repeated in every chunk
ADD_BATCH = 1_000          # Chroma refuses very large batches


def chunk_text(text: str, max_chars: int = 2000, overlap: int = 200) -> list[str]:
    """Split on line boundaries into ~max_chars chunks with a small overlap."""
    chunks, current = [], ""
    for line in text.splitlines():
        while len(line) > max_chars:  # very long single line
            chunks.append(line[:max_chars])
            line = line[max_chars - overlap :]
        if current and len(current) + len(line) + 1 > max_chars:
            chunks.append(current)
            current = current[-overlap:]
        current = f"{current}\n{line}" if current else line
    if current.strip():
        chunks.append(current)
    return chunks


def indexed_versions(username) -> dict[str, float]:
    """file path -> modified time, for this user's files already in the store."""
    metas = collection.get(where={"user": username}, include=["metadatas"])["metadatas"]
    return {m["path"]: m["modified"] for m in metas}


def is_document(path: Path) -> bool:
    # "~$" files are Office's locks of open documents, "._" files are macOS metadata.
    return (path.suffix.lower() in READERS and not path.name.startswith(("~$", "._"))
            and path.is_file())


def _pdf_chunks(path, progress):
    # Plain text is much faster than the markdown that the Reader agent uses.
    with pymupdf.open(path) as pdf:
        return [(f"Page {i}", chunk_text(page.get_text())) for i, page in enumerate(pdf, start=1)]


def _xlsx_chunks(path, progress):
    """Every chunk starts with the column names, so its values keep their meaning."""
    sections = []
    for name, table in load_sheets(path).items():
        table = table.dropna(how="all")
        if len(table):      # without rows, every column counts as empty
            table = table.dropna(how="all", axis="columns")
        if len(table) > MAX_SHEET_ROWS:
            progress(f"  {path.name}, sheet {name}: only the first {MAX_SHEET_ROWS} of "
                     f"{len(table)} rows can be searched")
            table = table.head(MAX_SHEET_ROWS)
        header = ", ".join(str(column) for column in table.columns)[:HEADER_CHARS]
        rows = chunk_text(table.to_csv(index=False, header=False))
        # A sheet with only column names is still findable.
        chunks = [f"Columns: {header}\n{c}" for c in rows] or ([header] if header else [])
        sections.append((f"Sheet {name}", chunks))
    return sections


def _office_chunks(path, progress):
    # Pictures come out as cut-off data, which means nothing to a search.
    return [(title, chunk_text(re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text).strip()))
            for title, text in READERS[path.suffix.lower()](str(path))]


def load_chunks(path: Path, progress=print) -> list[tuple[int, str, list[str]]]:
    """[(section number, title, chunks), ...]. A section is a page (PDF), slide
    (PowerPoint), sheet (Excel) or part (Word). Sections without text are left out."""
    load = {".pdf": _pdf_chunks, ".xlsx": _xlsx_chunks}.get(path.suffix.lower(), _office_chunks)
    return [(number, title, chunks)
            for number, (title, chunks) in enumerate(load(path, progress), start=1) if chunks]


def main(username, full: bool = False, progress=print) -> int:
    """Returns the number of files that were (re)indexed."""
    user = get_user(username)
    if user is None:
        raise ValueError(f"Unknown user {username!r}: sign up first.")
    return _sync(username, Path(user["root_dir"]), full, progress)


def sync_library(full: bool = False, progress=print) -> int:
    """Returns the number of files that were (re)indexed."""
    folder = library.get_folder()
    if folder is None:
        raise ValueError("There is no shared library. Choose its folder on the admin page.")
    return _sync(config.LIBRARY_OWNER, Path(folder), full, progress)


def _sync(username, root, full, progress):
    # A folder that is unavailable or may not be read looks empty below, and then all its
    # files would be removed from the store.
    try:
        os.listdir(root)
    except OSError as e:
        raise ValueError(f"The folder {root} is not available: {e.strerror}.") from e

    if full:
        collection.delete(where={"user": username})

    known = indexed_versions(username)
    files = sorted(p for p in root.rglob("*") if is_document(p))
    live = {str(p) for p in files}
    progress(f"Found {len(files)} documents in {root}.")

    # Drop files that were deleted or moved out of the root directory.
    for gone in set(known) - live:
        collection.delete(where={"$and": [{"user": username}, {"path": gone}]})
        progress(f"  removed {gone}")

    updated = 0
    for path in files:
        modified = path.stat().st_mtime
        # Not ==, because the store can round the last digit.
        if abs(known.get(str(path), 0) - modified) < 0.001:
            continue
        try:
            sections = load_chunks(path, progress)
        except Exception as e:
            progress(f"  cannot read {path.name}: {e}")
            continue

        # Repeat file name and section on every chunk so a fragment is still findable by name.
        # "page" is the section's number, also for files without pages.
        chunks, metas = [], []
        for number, title, texts in sections:
            for c in texts:
                chunks.append(f"File: {path.name} | {title.replace(' ', ': ', 1)}\n\n{c}")
                metas.append({"user": username, "file": path.name, "path": str(path),
                              "page": number, "section": title, "modified": modified})

        collection.delete(where={"$and": [{"user": username}, {"path": str(path)}]})
        vectors = embed(chunks)
        for start in range(0, len(chunks), ADD_BATCH):
            end = min(start + ADD_BATCH, len(chunks))
            collection.add(
                ids=[f"{username}:{path}:{i}" for i in range(start, end)],
                documents=chunks[start:end],
                embeddings=vectors[start:end],
                metadatas=metas[start:end],
            )
        updated += 1
        progress(f"  indexed {path.name} ({len(chunks)} chunks)")

    progress(f"Done. {updated} files updated, {collection.count()} chunks in Local_files.")
    return updated


if __name__ == "__main__":
    if "--library" in sys.argv:
        sync_library(full="--full" in sys.argv)
    else:
        main(sys.argv[1], full="--full" in sys.argv)
