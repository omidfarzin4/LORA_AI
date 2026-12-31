# Lora AI

Lora is a personal assistant with a Streamlit chat interface. A manager sends each
message to one of four specialized agents, or answers it directly. The agents
plan their steps with [LangGraph](https://langchain-ai.github.io/langgraph/) and
act through [MCP](https://modelcontextprotocol.io) tools.

| Agent | What it does | Tools |
|---|---|---|
| **Notion** | Reads and writes in your Notion workspace | Notion's hosted MCP server |
| **Research** | Searches saved chats and the documents in your folder; tells the time; calculates salary | `search`, `current_time`, `calculate_salary` |
| **File reader** (`Reader` in the code) | Reads, summarizes and searches a PDF, Word, PowerPoint or Excel file you attach, and calculates with Excel tables | `document_overview`, `read_document`, `search_document`, `query_table` |
| **Quality control** (`Morphotonics` in the code) | Measures intensity, defects and yield in waveguide images | `analyze_waveguide_image` |
| **General chat** | Answers general questions without an agent | None |

> **Status:** some parts are unfinished. See [Known limitations](#known-limitations).

## How it works

```mermaid
flowchart TD
    U[Your message] --> M{Manager}
    M -->|no agent needed| G[General chat]
    M --> A[Notion, Research, File reader or Quality control agent]
    A --> P[Planner]
    P -->|picks a tool| T[Executor runs it through MCP]
    T -->|fewer than 3 tool calls| P
    P -->|FINISH| R[Responder]
    T -->|3 tool calls made| R
    G --> O[Answer]
    R --> O
```

1. The **manager** picks an agent with the local `MODEL_light` model. You can also
   choose the agent yourself in the sidebar. Otherwise an attached image goes straight
   to quality control, and an attached document to the file reader.
2. The **planner** picks one tool at a time, or `FINISH`, and replies in JSON.
3. The **executor** runs the tool. Errors go back to the planner so it can react.
4. The **responder** writes the answer from the tool results and the chat history.

### Which model does what

| Step | Model | Runs on |
|---|---|---|
| Choosing the agent | `MODEL_light` | Local server |
| Planning | `gpt-5.5` (`PLANNER_MODEL["eco"]` in `src/config.py`) | OpenAI |
| Agent answers | `MODEL_light`, or your choice in the sidebar | Local server or OpenAI |
| General chat | `MODEL_heavy`, or your choice in the sidebar | Local server or OpenAI |
| Embeddings | `EMBEDDING_MODEL` | Local server |

**Privacy:** planning always uses OpenAI, even when a local model writes the
answer. When an agent runs, your message, the chat history and the tool results
(which can include Notion content, saved chats, document excerpts and text from attached
documents) are sent to OpenAI.

## Requirements

- Python 3.12 or newer and [uv](https://docs.astral.sh/uv/)
- An OpenAI-compatible local server, such as [Ollama](https://ollama.com), with
  two chat models and an embedding model
- An OpenAI API key, which all four agents need for planning
- A Notion account, for the Notion agent

## Installation

```bash
git clone https://github.com/omidfarzin4/LORA_AI.git
cd LORA_AI
uv sync
```

Create `src/.env`. The model names here are examples; use the ones on your server.

```ini
# Local OpenAI-compatible server
BASE_URL=http://localhost:11434/v1
API_KEY=ollama
MODEL_light=qwen3:1.7b
MODEL_heavy=qwen3:4b
EMBEDDING_MODEL=nomic-embed-text

# OpenAI
OpenAI_API_token=your-openai-key

# Vector stores (paths are relative to the project folder)
MEMORY_DB_PATH=./memorydb
MEMORY_TABLE_NAME=memory
Notion_DB_PATH=./Notiondb
Notion_TABLE_NAME=notion

# Encrypts the saved Notion login
MCP_TOKEN_KEY=your-generated-key
```

Generate `MCP_TOKEN_KEY` with:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

The app doesn't start without `API_KEY`, `MCP_TOKEN_KEY`, `MEMORY_DB_PATH` and
`Notion_DB_PATH`, even if you don't use Notion.

Optional settings:

| Variable | Default | Purpose |
|---|---|---|
| `MODEL_openai` | `gpt-5.5` | The `openai` choice in the sidebar |
| `MODEL_openai_mini` | `gpt-5.4-mini` | The `openai-mini` choice in the sidebar |
| `LOCAL_FILES_DB_PATH` | `./Local_filesdb` | Vector store for local files |

Git ignores `src/.env`, `users.json`, `access.json`, `project.json`, `usage.db`, the saved Notion login (`.mcp_tokens/`) and the
`memorydb/`, `Notiondb/` and `Local_filesdb/` stores. Keep them private.

## Usage

Start your local model server, then run this from the project folder:

```bash
uv run streamlit run src/app.py
```

Enter a username to sign in. A new user also gives a root directory: Lora reads every
PDF, Word (`.docx`), PowerPoint (`.pptx`) and Excel (`.xlsx`) file in it, including
subfolders, into `Local_filesdb/`, so the Research agent can search them. Each sign-in reads only new and edited files. Users are stored in `users.json`,
without passwords.

### Who can search what

The document store and the saved chats are shared databases, but every record has an owner. By
default users can search only their own files and chats. Give someone access to a
colleague's files or chats, or take it away, in the **Access** tab of the
[admin page](#admin-page), or from the project folder:

```bash
cd src && uv run python -m Users.access grant <user> <colleague> files
cd src && uv run python -m Users.access revoke <user> <colleague> chats
cd src && uv run python -m Users.access
```

The last command shows the rules, which are stored in `access.json`. They are checked at
every search. Chats saved before owners were recorded are hidden from everyone. A saved
chat can quote a colleague's file, and keeps that text after the access is taken away.

In the sidebar you can:

- start a new chat;
- save the chat to memory, so the Research agent can find it later;
- choose an agent, or leave it on **Automatic**;
- choose the model that writes the answers;
- re-scan your files, or sign out.

The first time the Notion agent runs, a browser window opens so you can log in to
Notion. The login is saved encrypted in `src/.mcp_tokens/`. Delete that folder to
log in again.

### Shared library (SharePoint)

The project can have one shared folder whose documents every signed-up user can search, next to
their own files. To use a SharePoint folder:

1. Open the folder in SharePoint and select **Sync** or **Add shortcut to OneDrive**.
   OneDrive on the computer that runs Lora then shows it as a normal folder.
2. Open the **Shared library** tab of the [admin page](#admin-page), enter the path of that
   folder and select **Save and read files**. On a Mac, OneDrive folders are in
   `~/Library/CloudStorage/`.

Lora doesn't check SharePoint's permissions: everyone who can sign in to Lora can search
everything in this folder. Files that are only online are downloaded when Lora reads them.
New and edited files are found after a **Re-scan**, or by running this, for example every
night:

```bash
cd src && uv run python -m Local_files.ingest --library
```

### Attach a file

Attach one file at a time in the chat box:

- **Documents** (`.pdf`, `.docx`, `.pptx`, `.xlsx`): ask for a summary, a specific fact,
  or a calculation on an Excel sheet. Each Excel sheet needs its column names in the
  first row.
- **Images** (`.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`, `.bmp`): see
  [Quality control](#quality-control).

You can ask follow-up questions about a file in the same chat. Attached files are saved
in a folder per user in `lora_uploads/` in the system's temporary folder, not in `Local_filesdb/`, so the
Research agent can't search them. The file reader only opens files you attached yourself.

### Admin page

See the users, the ingested files and how Lora is used, choose who can search what, set the
shared library, and delete users or their content:

```bash
uv run streamlit run src/admin.py --server.address localhost --server.port 8502
```

The **Access** tab draws everyone with their files and saved chats. Click a person, choose
the colleagues whose files or chats they can search, and select **Save access**.

Under **Delete** in the **Users** tab, choose a user and delete some of their content
(ingested files, saved chats, attached files, usage history), or the whole user. This can't
be undone. The documents in the user's own folder are kept, so while the account exists they are
ingested again at the next sign-in. Copies of Lora that use the same database paths in
`src/.env` share the files and chats, so deleting them here deletes them there too.

The page has no login, so it only works on the computer that runs it. Usage is recorded in `usage.db` from the first message sent through the app;
messages sent with `Manager.manager` are not counted, only their model calls. The log
holds usernames, times, agents, models, token counts and error types, not the text of
messages or answers.

### Command line

Ask one question, without chat history. There is no signed-in user here, so files and saved
chats are not searched:

```bash
cd src && uv run python -m Manager.manager
```

List the tools of the Research, file reader or quality control agent:

```bash
cd src && uv run python -m Agent.Research.mcp_client
cd src && uv run python -m Agent.Reader.mcp_client
cd src && uv run python -m Agent.QualityControl.mcp_client
```

Update a signed-up user's documents, or rebuild them with `--full`:

```bash
cd src && uv run python -m Local_files.ingest <username>
cd src && uv run python -m Local_files.ingest <username> --full
```

## Quality control

The image analysis packages are installed by `uv sync`, and the trained YOLO models are
included in `models/`. If either is missing, image upload stays hidden in the app.

The agent expects an 8-bit Lumina reflective-channel image of a waveguide
substrate, laid out in a 3 × 3 grid unless you say otherwise. It reports:

- **Intensity:** brightness (0–255) of each incoupler, expander and outcoupler.
- **Defects:** the number and size of defects per waveguide, and how many are in a
  critical zone.
- **Yield:** the share of waveguides that were fully inspected and have no defect
  in a critical zone.

Annotated images are saved in `lora_uploads/annotated/` in the system's temporary
folder. The operating system deletes them after a while, so copy the ones you want to keep.

## Project structure

```
assets/                  Logo (light and dark theme) and browser tab icon
models/                  YOLO models for quality control
src/
├── app.py               Streamlit chat interface
├── admin.py             Admin page (users, access, files, shared library and usage)
├── branding.py          Shows the logo on both pages
├── chat_backend.py      Connects the interface to the agents
├── config.py            Settings, loaded from src/.env
├── llm.py               Chat and embedding calls (local server and OpenAI)
├── Manager/manager.py   Chooses the agent
├── Agent/
│   ├── state.py         State shared by the graph's steps
│   ├── responder.py     Writes the final answer (all agents)
│   ├── Notion/          Notion agent
│   ├── Research/        Research agent and its MCP server
│   ├── Reader/          File reader agent and its MCP server
│   └── QualityControl/  Quality control agent, MCP server and image analysis
├── Admin/overview.py    Collects the data for the admin page
├── Admin/access_graph.py  Draws who can search what
├── Admin/delete.py      Deletes users and their content
├── Usage/usage.py       Records messages and model calls
├── Users/users.py       Usernames and their root directories
├── Users/access.py      Who may search whose files and chats
├── Local_files/ingest.py  Reads documents into the vector store
├── Local_files/documents.py  Extracts the text of every supported file type
├── Local_files/library.py  The folder of the shared library
├── Memory/              Saves chats to the vector store
├── Context/RAG.py       Vector store search helpers (imported, but not called yet)
└── MCP/                 Earlier shared MCP client and server (not used by the agents)
```

Each agent folder has the same parts: `agent.py` (entry point), `graph.py`
(LangGraph flow), `planner.py`, `executor.py` and `mcp_client.py`.

## Extending Lora

**Add a tool:** add a function with `@mcp.tool()` to the agent's `server.py`. The
planner finds it automatically and reads its docstring, so describe when to use it.

**Add an agent:**

1. Copy an existing agent folder in `src/Agent/` and update its imports and
   `LOCAL_SERVER_PATH`.
2. Describe it in `agent_desc` and add a branch for it in `src/Manager/manager.py`.
3. Add it to `AGENTS` in `src/chat_backend.py`, and to `AGENT_LABELS` and
   `AGENT_ICONS` in `src/app.py`.

**Change the embedding model:** existing vectors only work with the model that
made them, so delete `memorydb/` and `Local_filesdb/` after changing `EMBEDDING_MODEL`, then sign in
again to rebuild the document store. This also deletes your saved chats.

## Known limitations

- **`src/Chatbot.py` doesn't run.** It imports `Agent.agent`, which no longer
  exists. Use the Streamlit app instead.
- **The Notion agent can't be started on its own**, because its MCP client looks
  for `.env` in the wrong folder. It loads normally through the app and the manager.
- **`Notiondb/` isn't used.** The Notion agent works through Notion's MCP server.
- **Scanned PDFs can't be searched** by the Research agent, because it needs a text layer.
  The same goes for pictures in Word, PowerPoint and Excel files.
- **Long Excel sheets are only partly searched:** the first 2,000 rows of each sheet are
  stored (`MAX_SHEET_ROWS` in `src/Local_files/ingest.py`). Attach the file in the chat to
  calculate with all rows.
- **Old Office files** (`.doc`, `.ppt`, `.xls`) are skipped. Save them in the new format.
- **Sign-in is not access control.** There are no passwords, so anyone can type a
  colleague's username and get their access. Only run Lora where you trust everyone who can open it.
- **`requirement.txt` is out of date.** Install with `uv sync` instead.
- **There are no automated tests.**
