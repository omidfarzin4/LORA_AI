"""Fetch meeting notes from Notion and turn them into plain text.

Workspace layout this expects:
    List of Stakeholders (data source)
      └── <Stakeholder> (page)
            └── Meetings (database)
                  └── <Meeting> (page, may contain a Notion AI transcription block)
"""

from dataclasses import dataclass

from notion_client import Client
from notion_client.helpers import iterate_paginated_api

# Block types whose text we keep, mapped to a prefix that preserves a bit of structure.
TEXT_BLOCKS = {
    "paragraph": "",
    "heading_1": "# ",
    "heading_2": "## ",
    "heading_3": "### ",
    "bulleted_list_item": "- ",
    "numbered_list_item": "- ",
    "to_do": "- [ ] ",
    "toggle": "",
    "quote": "> ",
    "callout": "",
    "code": "",
}

# Sub-sections of a Notion AI meeting transcription block.
TRANSCRIPTION_SECTIONS = {
    "summary_block_id": "Summary",
    "notes_block_id": "Notes",
    "transcript_block_id": "Transcript",
}


@dataclass
class MeetingNote:
    id: str
    title: str
    url: str
    last_edited: str
    stakeholder: str
    header: str  # short context line repeated at the top of every chunk
    body: str


def _plain(rich_text: list) -> str:
    return "".join(rt.get("plain_text", "") for rt in rich_text)


def _page_title(page: dict) -> str:
    for prop in page.get("properties", {}).values():
        if prop.get("type") == "title":
            return _plain(prop["title"]) or "Untitled"
    return "Untitled"


def _page_properties(page: dict) -> dict[str, str]:
    """Simple properties (date, role, team, tags...) as {name: value}."""
    values = {}
    for name, prop in page.get("properties", {}).items():
        kind = prop.get("type")
        value = None
        if kind == "rich_text":
            value = _plain(prop["rich_text"])
        elif kind == "date" and prop["date"]:
            value = prop["date"]["start"]
        elif kind in ("select", "status") and prop[kind]:
            value = prop[kind]["name"]
        elif kind == "multi_select":
            value = ", ".join(o["name"] for o in prop["multi_select"])
        elif kind == "people":
            value = ", ".join(p.get("name", "") for p in prop["people"])
        if value:
            values[name] = value
    return values


def _children(notion: Client, block_id: str) -> list[dict]:
    return list(iterate_paginated_api(notion.blocks.children.list, block_id=block_id))


def _query_data_source(notion: Client, data_source_id: str) -> list[dict]:
    return list(iterate_paginated_api(notion.data_sources.query, data_source_id=data_source_id))


def _block_lines(notion: Client, block_id: str, depth: int = 0, visited: set | None = None) -> list[str]:
    visited = set() if visited is None else visited
    if block_id in visited:
        return []
    visited.add(block_id)

    lines = []
    for block in _children(notion, block_id):
        kind = block["type"]
        body = block.get(kind, {})
        indent = "  " * depth

        if kind in TEXT_BLOCKS:
            text = _plain(body.get("rich_text", []))
            prefix = "- [x] " if kind == "to_do" and body.get("checked") else TEXT_BLOCKS[kind]
            if text.strip():
                lines.append(indent + prefix + text)
        elif kind == "table_row":
            lines.append(indent + " | ".join(_plain(cell) for cell in body["cells"]))

        if kind == "transcription":
            # The summary/notes/transcript live in separate blocks referenced by ID.
            lines.append(f"\nTranscription: {_plain(body.get('title', []))}")
            for key, label in TRANSCRIPTION_SECTIONS.items():
                child_id = body.get("children", {}).get(key)
                if not child_id:
                    continue
                try:
                    section = _block_lines(notion, child_id, depth + 1, visited)
                except Exception as e:
                    print(f"    cannot read {label}: {e}")
                    continue
                if section:
                    lines += [f"\n{label}:", *section]
        # Child pages/databases are separate records, so don't descend into them here.
        elif block.get("has_children") and kind not in ("child_page", "child_database"):
            try:
                lines.extend(_block_lines(notion, block["id"], depth + 1, visited))
            except Exception as e:
                print(f"    cannot read nested block: {e}")
    return lines


def _meetings_database_id(notion: Client, stakeholder_id: str) -> str | None:
    """The first inline database on a stakeholder page whose title mentions 'meeting'."""
    for block in _children(notion, stakeholder_id):
        if block["type"] == "child_database" and "meeting" in block["child_database"]["title"].lower():
            return block["id"]
    return None


def list_meetings(notion: Client, stakeholders_data_source_id: str) -> list[tuple[dict, dict]]:
    """Every (stakeholder page, meeting page) pair in the workspace."""
    pairs = []
    for stakeholder in _query_data_source(notion, stakeholders_data_source_id):
        name = _page_title(stakeholder)
        try:
            db_id = _meetings_database_id(notion, stakeholder["id"])
            if not db_id:
                continue
            database = notion.databases.retrieve(database_id=db_id)
            for source in database.get("data_sources", []):
                for meeting in _query_data_source(notion, source["id"]):
                    pairs.append((stakeholder, meeting))
        except Exception as e:
            print(f"  skipping stakeholder '{name}': {e}")
    return pairs


def load_meeting(notion: Client, stakeholder: dict, meeting: dict) -> MeetingNote:
    who = _page_title(stakeholder)
    title = _page_title(meeting)
    who_props = _page_properties(stakeholder)       # e.g. Roll, Team
    meeting_props = _page_properties(meeting)       # e.g. Date, Tags

    who_desc = ", ".join([who, *who_props.values()])
    header = f"Stakeholder: {who_desc} | Meeting: {title}"
    if "Date" in meeting_props:
        header += f" | Date: {meeting_props['Date']}"

    lines = [f"{k}: {v}" for k, v in meeting_props.items()]
    lines += ["", *_block_lines(notion, meeting["id"])]
    return MeetingNote(
        id=meeting["id"],
        title=title,
        url=meeting.get("url", ""),
        last_edited=meeting["last_edited_time"],
        stakeholder=who,
        header=header,
        body="\n".join(lines).strip(),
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


# --- Whole-workspace crawl ---------------------------------------------------
# Used for a general workspace: every page shared with the integration becomes one
# record. The "stakeholder" slot is filled with the page's top-level section
# (e.g. "Product", "Finance"), so ingest.py, rag.py and the stakeholder filter keep working.


def _title_of(obj: dict) -> str:
    if obj.get("object") == "page":
        return _page_title(obj)
    return _plain(obj.get("title", [])) or "Untitled"  # data sources keep their title at the top level


def _norm_id(page_id: str) -> str:
    """Notion IDs appear with and without dashes (API vs. URL); compare them dashless."""
    return page_id.replace("-", "").lower()


def list_pages(notion: Client, root_id: str | None = None) -> list[tuple[str, dict]]:
    """Every live page shared with the integration, as (section name, page) pairs.

    With root_id, only the root page and pages beneath it are returned. The root page
    itself must be shared with the integration, or nothing will match.
    """
    root = _norm_id(root_id) if root_id else None
    pages = list(iterate_paginated_api(notion.search, filter={"property": "object", "value": "page"}))
    sources = list(iterate_paginated_api(notion.search, filter={"property": "object", "value": "data_source"}))
    nodes = {o["id"]: o for o in pages + sources}
    block_parents: dict[str, dict] = {}

    def up(obj: dict) -> dict | None:
        """The shared page/data source directly above obj, or None at the top."""
        parent = obj.get("parent", {})
        if parent.get("type") == "database_id":  # a data source: jump to the database's own parent
            parent = obj.get("database_parent", {})
        while parent.get("type") == "block_id":  # page sitting inside a toggle, column, ...
            block_id = parent["block_id"]
            if block_id not in block_parents:
                try:
                    block_parents[block_id] = notion.blocks.retrieve(block_id=block_id).get("parent", {})
                except Exception:
                    block_parents[block_id] = {}
            parent = block_parents[block_id]
        key = parent.get(parent.get("type", ""), None)
        return nodes.get(key) if isinstance(key, str) else None

    pairs = []
    for page in pages:
        if page.get("in_trash") or page.get("archived"):
            continue
        top, seen = page, {page["id"]}
        while (above := up(top)) and above["id"] not in seen:
            seen.add(above["id"])
            top = above
        if root and root not in {_norm_id(i) for i in seen}:
            continue  # outside the chosen root page
        pairs.append((_title_of(top), page))

    if root and not pairs:
        print(f"  no pages found under root {root_id}: is that page shared with the integration?")
    return pairs


def load_page(notion: Client, section: str, page: dict) -> MeetingNote:
    title = _page_title(page)
    props = _page_properties(page)  # database rows: status, owner, tags, dates...

    header = f"Section: {section} | Page: {title} | Edited: {page['last_edited_time'][:10]}"
    lines = [f"Title: {title}", *(f"{k}: {v}" for k, v in props.items())]
    lines += ["", *_block_lines(notion, page["id"])]
    return MeetingNote(
        id=page["id"],
        title=title,
        url=page.get("url", ""),
        last_edited=page["last_edited_time"],
        stakeholder=section,
        header=header,
        body="\n".join(lines).strip(),
    )
