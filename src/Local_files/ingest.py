"""Sync a user's PDF files (everything under the user's root directory) into the shared
Local_files database. Only new or edited files are re-embedded.

    python -m Local_files.ingest <username>          # incremental sync
    python -m Local_files.ingest <username> --full   # wipe this user's files and rebuild
"""

import sys
from pathlib import Path

import chromadb
import pymupdf

import config
from llm import embed
from Users.users import get_user

_chroma = chromadb.PersistentClient(path=config.Local_files_DB["path"])
collection = _chroma.get_or_create_collection(
    config.Local_files_DB["name"], metadata={"hnsw:space": "cosine"}
)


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


def load_pdf(path: Path) -> list[tuple[int, str]]:
    """[(page number, text), ...] for the pages that have text."""
    with pymupdf.open(path) as pdf:
        return [(i, page.get_text()) for i, page in enumerate(pdf, start=1)
                if page.get_text().strip()]


def main(username, full: bool = False, progress=print) -> int:
    """Returns the number of files that were (re)indexed."""
    user = get_user(username)
    if user is None:
        raise ValueError(f"Unknown user {username!r}: sign up first.")
    root = Path(user["root_dir"])

    if full:
        collection.delete(where={"user": username})

    known = indexed_versions(username)
    files = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf")
    live = {str(p) for p in files}
    progress(f"Found {len(files)} PDF files in {root}.")

    # Drop files that were deleted or moved out of the root directory.
    for gone in set(known) - live:
        collection.delete(where={"$and": [{"user": username}, {"path": gone}]})
        progress(f"  removed {gone}")

    updated = 0
    for path in files:
        modified = path.stat().st_mtime
        if known.get(str(path)) == modified:
            continue
        try:
            pages = load_pdf(path)
        except Exception as e:
            progress(f"  cannot read {path.name}: {e}")
            continue

        # Repeat file name and page on every chunk so a fragment is still findable by name.
        chunks, metas = [], []
        for page_number, text in pages:
            for c in chunk_text(text):
                chunks.append(f"File: {path.name} | Page: {page_number}\n\n{c}")
                metas.append({"user": username, "file": path.name, "path": str(path),
                              "page": page_number, "modified": modified})

        collection.delete(where={"$and": [{"user": username}, {"path": str(path)}]})
        if chunks:
            collection.add(
                ids=[f"{username}:{path}:{i}" for i in range(len(chunks))],
                documents=chunks,
                embeddings=embed(chunks),
                metadatas=metas,
            )
        updated += 1
        progress(f"  indexed {path.name} ({len(chunks)} chunks)")

    progress(f"Done. {updated} files updated, {collection.count()} chunks in Local_files.")
    return updated


if __name__ == "__main__":
    main(sys.argv[1], full="--full" in sys.argv)
