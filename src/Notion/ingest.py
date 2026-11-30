"""Sync every shared Notion page into the vector store. Only new or edited pages are re-embedded.

    python ingest.py          # incremental sync
    python ingest.py --full   # wipe and rebuild
"""

import sys

from notion_client import Client

import config
from Notion.notion_loader import chunk_text, list_pages, load_page
from Notion.rag import collection, embed


def indexed_versions() -> dict[str, str]:
    """page_id -> last_edited_time for everything already in the store."""
    metas = collection.get(include=["metadatas"])["metadatas"]
    return {m["page_id"]: m["last_edited"] for m in metas}


def main(full: bool = False) -> None:
    notion = Client(auth=config.Notion_API)
    if full and collection.count():
        collection.delete(where={"page_id": {"$ne": ""}})

    known = indexed_versions()
    pairs = list_pages(notion, config.Notion_page_ID)
    live_ids = {meeting["id"] for _, meeting in pairs}
    print(f"Found {len(pairs)} pages.")

    # Drop meetings that were deleted or unshared in Notion.
    for gone in set(known) - live_ids:
        collection.delete(where={"page_id": gone})
        print(f"  removed {gone}")

    updated = 0
    for stakeholder, meeting in pairs:
        if known.get(meeting["id"]) == meeting["last_edited_time"]:
            continue
        note = load_page(notion, stakeholder, meeting)
        # Repeat who/what/when on every chunk so a transcript fragment is still findable by name.
        chunks = [f"{note.header}\n\n{c}" for c in chunk_text(note.body)]
        collection.delete(where={"page_id": note.id})
        if chunks:
            collection.add(
                ids=[f"{note.id}:{i}" for i in range(len(chunks))],
                documents=chunks,
                embeddings=embed(chunks),
                metadatas=[
                    {"page_id": note.id, "title": note.title, "url": note.url,
                     "stakeholder": note.stakeholder, "last_edited": note.last_edited}
                    for _ in chunks
                ],
            )
        updated += 1
        print(f"  indexed {note.stakeholder} / '{note.title}' ({len(chunks)} chunks)")

    print(f"Done. {updated} pages updated, {collection.count()} chunks in store.")


if __name__ == "__main__":
    main(full="--full" in sys.argv)
