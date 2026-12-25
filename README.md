# Lora AI

Lora is a personal assistant with a Streamlit chat dashboard. It answers questions
using your Notion pages, your PDF files, your saved chats and
[MCP](https://modelcontextprotocol.io) tools, and says where each fact came from.
It can also analyze pictures of waveguide substrates for intensity, defects and yield.

Lora plans its steps with [LangGraph](https://langchain-ai.github.io/langgraph/).
Answers can be written by a local model or by OpenAI.

## How it works

```mermaid
flowchart TD
    U[Your message] --> C[Choose sources]
    C --> S[Search Notion, PDF files and saved chats]
    S --> P[Planner]
    P -->|picks a tool| T[Executor runs it through MCP]
    T -->|fewer than 3 tool calls| P
    P -->|FINISH| R[Responder]
    T -->|3 tool calls made| R
    R --> O[Answer with sources]
```

1. **Choose sources.** Lora decides whether to search your Notion pages, the PDF
   files, both or neither. Saved chats are always searched.
2. **Search.** The question is embedded and compared with three Chroma vector stores:

   | Store | Contains | Filled by |
   |---|---|---|
   | `Notiondb/` | Notion pages | `Notion.ingest` |
   | `Local_filesdb/` | Every user's PDF files | Signing in, or **Re-scan my files** |
   | `memorydb/` | Saved chats | **Save chat to Memory** |

3. **Plan and act.** The planner picks one tool at a time, or `FINISH`, and the
   executor runs it. Errors go back to the planner so it can react.
4. **Respond.** The responder writes the answer and cites its sources: the Notion
   page, the PDF file with page and owner, or the date of the saved chat.

### Tools

Tools come from two MCP servers. Their names start with the server's name, for
example `locals_current_time`.

| Server | Tools |
|---|---|
| `locals` (`src/server.py`) | `current_time`, `calculate_salary`, `analyze_waveguide_image` |
| `notion` (`https://mcp.notion.com/mcp`) | Notion's own tools for your workspace |

### Which model does what

| Step | Model | Runs on |
|---|---|---|
| Choosing sources and planning | `gpt-5.5` (`PLANNER_MODEL["eco"]` in `src/config.py`) | OpenAI |
| Writing the answer | `MODEL_light`, or your choice in the sidebar | Local server or OpenAI |
| Embeddings | `EMBEDDING_MODEL` | Local server |
| Picture analysis | YOLO models in `models/` | Your computer |

**Privacy:** planning always uses OpenAI, even when a local model writes the
answer. Your message, the chat history, the search results (Notion, PDF and saved
chat excerpts) and the tool results are sent to OpenAI.

## Requirements

- Python 3.12 or newer and [uv](https://docs.astral.sh/uv/)
- An OpenAI-compatible local server, such as [Ollama](https://ollama.com), with the
  chat and embedding models named in `src/.env`
- An OpenAI API key, for planning
- A Notion account, because Lora connects to Notion's MCP server for every message
- To search your Notion pages: a Notion integration token, with the pages shared
  with that integration

## Installation

```bash
git clone https://github.com/omidfarzin4/LORA_AI.git
cd LORA_AI
uv sync
```

### 1. Create `src/.env`

The model names here are examples; use the ones on your server.

```ini
# Local OpenAI-compatible server
BASE_URL=http://localhost:11434/v1
API_KEY=ollama
MODEL_light=qwen3:1.7b
MODEL_heavy=qwen3:4b
EMBEDDING_MODEL=nomic-embed-text

# OpenAI
OpenAI_API_token=your-openai-key

# Notion search
Notion_API_token=your-notion-integration-token
Notion_page_ID=your-root-page-id

# Vector stores (paths are relative to the project folder)
MEMORY_DB_PATH=./memorydb
MEMORY_TABLE_NAME=chat_memory
Notion_DB_PATH=./Notiondb
Notion_TABLE_NAME=notion_pages

# Encrypts the saved Notion login
MCP_TOKEN_KEY=your-generated-key
```

Only the root page and the pages below it are synced. Leave `Notion_page_ID` out to
sync every page shared with the integration.

Generate `MCP_TOKEN_KEY` with:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Optional settings:

| Variable | Default | Purpose |
|---|---|---|
| `MODEL_openai` | `gpt-5.5` | The `openai` choice in the sidebar |
| `MODEL_openai_mini` | `gpt-5.4-mini` | The `openai-mini` choice in the sidebar |
| `LOCAL_FILES_DB_PATH` | `./Local_filesdb` | Vector store for PDF files |

### 2. Sync your Notion pages

```bash
cd src && uv run python -m Notion.ingest
```

Run it again whenever you want to update the store; only new or edited pages are
embedded again. If you skip this step, Lora can't search your Notion pages, but
everything else works.

## Usage

Start your local model server, then run this from the project folder:

```bash
uv run streamlit run dashboard/app.py
```

**Sign in.** Enter a username. New users also choose the folder where they keep their
PDF files. Lora indexes all PDFs in that folder and its subfolders, and updates them
at each sign-in.

**Log in to Notion.** With your first message, a browser window opens so you can log in
to Notion's MCP server. The login is saved encrypted in `.mcp_tokens/`. Delete that
folder to log in again.

In the sidebar you can:

- re-scan your PDF files, or sign out;
- choose the model that writes the answers;
- turn the Notion search on or off;
- save the chat to Memory, or clear it.

### Analyze a waveguide picture

Attach a PNG or JPG in the chat box and ask, for example, "check the defects" or "how
uniform is the intensity?". The picture must be an 8-bit Lumina reflective-channel
image. Lora assumes a 3 × 3 grid; say so if yours is different ("this is a 4x3 grid").
The picture stays available for follow-up questions until you attach another one,
clear the chat or sign out.

The answer includes annotated pictures:

- **Intensity:** the detected incouplers, expanders and outcouplers, with the zones
  that were measured.
- **Defects:** critical zones in orange and blue, critical defects in red and other
  defects in white.

A waveguide passes when it was fully inspected and has no defect in a critical zone.
One that couldn't be fully inspected counts against the yield.

To run the analysis without the chat:

```bash
cd src && uv run python -m Vision.quality_control /path/to/image.png 3 3
```

The analysis is adapted from
[DigitalTechnologyGraduation](https://github.com/omidfarzin4/DigitalTechnologyGraduation).

### Command line

| Task | Command |
|---|---|
| Chat in the terminal (type `bye` to save the chat and quit) | `cd src && uv run python Chatbot.py` |
| Ask one question | `cd src && uv run python agent.py` |
| List all MCP tools | `uv run python src/mcp_client.py` |
| Rebuild the Notion store | `cd src && uv run python -m Notion.ingest --full` |
| Sync a user's PDF files | `cd src && uv run python -m Local_files.ingest <username>` |
| Rebuild a user's PDF files | `cd src && uv run python -m Local_files.ingest <username> --full` |

In the terminal chat, each question is answered separately: Lora doesn't see your
earlier messages.

## Your data

These stay on your computer and are ignored by Git. Keep them private.

| Path | Contains |
|---|---|
| `src/.env` | API keys and settings |
| `.mcp_tokens/` | Encrypted Notion login |
| `users.json` | Usernames and their PDF folders |
| `uploads/` | Uploaded and annotated pictures |
| `Notiondb/`, `Local_filesdb/`, `memorydb/` | Vector stores |

**Sign-in is not access control.** There are no passwords, and all users share the same
PDF, Notion and saved-chat stores. Only run Lora where you trust everyone who can open it.

## Project structure

```
dashboard/app.py         Streamlit dashboard
models/                  YOLO models for the picture analysis
src/
├── config.py            Settings, loaded from src/.env
├── llm.py               Chat and embedding calls (local server and OpenAI)
├── agent.py             One run: choose sources, search, plan, answer
├── graph.py             LangGraph flow
├── planner.py           Chooses the sources and the next tool
├── executor.py          Runs a tool through MCP
├── responder.py         Writes the final answer
├── state.py             State shared by the graph's steps
├── mcp_client.py        MCP connections and the Notion login
├── server.py            Local MCP tools
├── Chatbot.py           Terminal chat
├── RAG/                 Searches the three vector stores
├── Notion/              Loads, splits and syncs Notion pages
├── Local_files/         Syncs PDF files
├── Memory/              Saves chats
├── Users/               Usernames and their PDF folders
└── Vision/              Waveguide picture analysis
```

## Extending Lora

- **Add a tool:** add a function with `@mcp.tool()` to `src/server.py`. The planner
  finds it automatically and reads its docstring, so describe when to use it.
- **Add a model:** add it to `LOCAL_MODELS` or `OPENAI_MODELS` in `src/llm.py`. For a
  local model, also add it to `RESPONDER_MODEL["local"]` in `src/config.py`; otherwise
  it is sent to OpenAI.
- **Change the embedding model:** existing vectors only work with the model that made
  them. After changing `EMBEDDING_MODEL`, delete the three vector stores, then repeat
  installation step 2 and sign in again. This also deletes your saved chats.

## Known limitations

- PDFs without a text layer, such as scans, can't be searched.
- There are no automated tests yet; the files in `test/` are only a start.
