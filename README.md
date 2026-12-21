# Agentic AI

A personal assistant that answers questions using your Notion pages, your past
conversations, and MCP tools. It plans its steps with LangGraph, can run on
local models (through an OpenAI-compatible server such as Ollama) or on OpenAI,
and has a Streamlit chat dashboard.

## How it works

For each message:

1. **Retrieve sources.** The question is embedded and searched in two Chroma
   vector stores:
   - `Notiondb/`: your Notion pages, synced by `Notion/ingest.py`. This can be
     turned off from the dashboard.
   - `memorydb/`: past conversations you saved from the dashboard.
2. **Connect to MCP servers** (`src/mcp_client.py`):
   - `locals`: `src/server.py`, a local FastMCP server with
     `current_time`, `calculate_salary` and `analyze_waveguide_image`.
   - `notion`: Notion's hosted MCP server (`https://mcp.notion.com/mcp`),
     with an OAuth login.

   Because there are two servers, tool names have the server name in front,
   for example `locals_current_time`.
3. **Plan → act loop** (`src/graph.py`):
   - The **planner** picks one tool, or `FINISH`, and replies in JSON.
   - The **executor** runs that tool through MCP.
   - This repeats until the planner says `FINISH` or there have been
     `max_attempts` (3) tool calls.
4. **Respond.** The responder writes the answer from the sources and the tool
   results, and says where each fact came from (the Notion page, or the date of
   the saved conversation).

```
START → planner ──FINISH──→ responder → END
          ↑   └──tool──→ executor ──(attempts left)──┘
          └──────────────────────┘     (else → responder)
```

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- An OpenAI-compatible server for the local chat and embedding models, for
  example [Ollama](https://ollama.com), with the models named in `.env`.
  Embeddings always use this local server, even when you chat with OpenAI.
- A Notion integration token, with your pages shared with it (for the sync).
- Optional: an OpenAI API key, to use OpenAI models for planning and responding.

## Setup

```bash
uv sync
```

Create `src/.env`:

```ini
# Local OpenAI-compatible server (e.g. Ollama)
BASE_URL=http://localhost:11434/v1
API_KEY=ollama
MODEL_light=qwen3:1.7b        # default model
MODEL_heavy=qwen3:4b
EMBEDDING_MODEL=nomic-embed-text

# OpenAI (optional; planner and responder only, never embeddings)
OpenAI_API_token=sk-...
# MODEL_openai=gpt-5.5        # defaults shown
# MODEL_openai_mini=gpt-5.4-mini

# Notion sync (RAG)
Notion_API_token=secret_...
Notion_page_ID=...            # root page / data source to sync from

# Vector stores (paths relative to the project root)
MEMORY_DB_PATH=./memorydb
MEMORY_TABLE_NAME=...
Notion_DB_PATH=./Notiondb
Notion_TABLE_NAME=...

# Encrypts the saved Notion MCP login in .mcp_tokens/
MCP_TOKEN_KEY=...
```

Generate `MCP_TOKEN_KEY` with:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

`src/.env` and `.mcp_tokens/` are git-ignored. Keep them private.

## Usage

### Sync Notion pages into the vector store

Run from `src/`. Only new or edited pages are embedded again:

```bash
cd src && uv run python -m Notion.ingest
```

To wipe the store and rebuild it:

```bash
cd src && uv run python -m Notion.ingest --full
```

### Run the dashboard

```bash
uv run streamlit run dashboard/app.py
```

In the sidebar you can:
- choose the LLM (local `light` / `heavy`, or `openai` / `openai-mini` when an
  OpenAI key is set);
- turn the Notion search on or off;
- save the chat to Memory, or clear it.

The first time it connects, a browser window opens so you can log in to
Notion's MCP server. The login is saved encrypted in `.mcp_tokens/`, so after
that you aren't asked again. To log in again, delete that folder.

### Analyze a waveguide picture

Attach a PNG or JPG (Lumina reflective channel, 8-bit) with the attach button in the chat
box and ask for example "check the defects" or "how uniform is the intensity?". Lora assumes
a 3x3 grid; say so if it is different ("this is a 4x3 grid"). The picture stays available for
follow-up questions until you attach another one or clear the chat.

The answer shows the detected components (intensity) and the defect map. Critical zones are
orange and blue, critical defects red, other defects white. A waveguide passes when it has no
defect in a critical zone; one that could not be fully inspected counts against the yield.
Pictures are saved in `uploads/` (git-ignored).

The analysis is adapted from
[DigitalTechnologyGraduation](https://github.com/omidfarzin4/DigitalTechnologyGraduation).
To run it without the chat:

```bash
cd src && uv run python -m Vision.quality_control /path/to/image.png 3 3
```

### Command line

```bash
cd src && uv run python new_agent.py      # ask one question in the terminal
uv run src/mcp_client.py                  # connect and list all MCP tools
```

## Project layout

```
dashboard/app.py        Streamlit chat UI
src/
  config.py             loads src/.env; paths, model names, system prompt
  llm.py                all LLM calls: chat (local or OpenAI), embeddings
  new_agent.py          one agent run: retrieve → MCP connect → graph → answer
  graph.py              LangGraph: planner → executor loop → responder
  planner.py            chooses the next tool (JSON)
  executor.py           runs a tool through MCP
  responder.py          writes the final answer with citations
  state.py              AgentState
  mcp_client.py         MCP servers, Notion OAuth with saved login
  server.py             local FastMCP tool server
  RAG/RAG.py            search in memorydb/ and Notiondb/
  Memory/               save chat sessions to memorydb/
  Vision/               intensity and defect analysis of waveguide pictures
  Notion/               Notion loader, chunking, ingest, vector store
models/                 YOLO models for the picture analysis
Notiondb/, memorydb/    Chroma vector stores
```

## Adding things

- **A tool:** add an `@mcp.tool()` function to `src/server.py`. The planner
  sees it automatically as `locals_<name>`. Its docstring is what the planner
  reads, so describe when to use it.
- **A chat model:** add it to `LOCAL_MODELS` or `OPENAI_MODELS` in `src/llm.py`.
- **The embedding model** can't be changed on its own: the stored vectors were
  made with it. If you change `EMBEDDING_MODEL`, rebuild `Notiondb/` with
  `--full` and expect existing Memory entries to stop matching.
