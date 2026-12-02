# Nimbus ☁️

**AI-Native Project Management System**

Nimbus is a modern, high-performance project management tool designed to replace legacy systems. It features a real-time Kanban board, local AI integration for planning, triage, and semantic search, and a dedicated client portal.

## 🚀 Features

*   **Local AI Intelligence (MLX + Apple Silicon):**
    *   **🤖 AI Project Planner:** Turn natural language "brain dumps" into structured project tasks, **automatically scheduling them** with balanced due dates across the work week.
        *   **Project Selection:** Pick an existing project or create a new one before creating issues.
    *   **📅 AI Schedule:** 
        *   **Input:** Open (non-done, non-canceled) issues that are **unscheduled** (no due date), **scheduled for today/future**, or **mis-scheduled far in the future**.
        *   **Constraint:** Overdue tasks (due before today) are **skipped** to prevent moving them automatically.
        *   **Output:** Updated `due_date` for every affected issue.
        *   **Capacity:** Processes **20 tasks per batch**, scalable to **150 tasks**.
        *   **Live Calendar Updates & Real-Time Progress:** Features a live animated progress bar polling `GET /api/v1/ai/schedule/progress` every 750ms with processed/total task counters, alongside 4-second calendar polling so tasks populate in real time as each batch commits — no waiting for the full run to finish.
        *   **Logic:** Shares `app.core.scheduling` with new-email create — a date mentioned as a bound in the task ("ends December 4", "through November 28", "submit by …") is pinned; urgent/high and time-sensitive content prefer early days; Feedback applies only to tasks that share a phrase with the one you rated. Other tasks go to the lightest weekday. Far-future and unscheduled tasks are placed first across the next 10 weekdays.
    *   **📣 Task Feedback:** On Issue Detail, under Due Date, rate whether schedule/priority felt right. Ratings upsert per user+issue and retrain per-user preferences used by scheduling and triage (no model fine-tune).
    *   **✨ Smart Search:** A dedicated search dialog in the header that uses vector embeddings to find relevant issues by meaning. Results link directly to the issue detail view.
    *   **🧭 Similar Issues:** Detects likely duplicates when creating new issues.
    *   **🪄 AI Auto-Triage:** A "Wand" button in the Create Issue dialog that automatically suggests the issue priority using Llama 3.2 via MLX.
    *   **📝 AI Summary:** Generates a concise issue summary with next steps.
    *   **🔎 AI Filters:** Convert natural language into structured filters in List view.
    *   **🧾 Client Updates:** Drafts weekly client updates per project.
    *   **🔗 Dependency Detection:** Suggests issue dependencies from project context.
    *   **Unified AI Buttons:** Consistent AI button styling across the app.
    *   **Automatic Embedding:** Every issue is automatically vectorized on creation/update using `nomic-ai/nomic-embed-text-v1` via sentence-transformers.
*   **Interactive Views:**
    *   **Dynamic Sprint Plan (My Calendar):** A user-centric timeline showing all tasks assigned to you across **all projects**. Features a bounded 2-week sprint window (10 weekdays from today + up to 7-day overdue lookback), an "outside this plan" dropdown menu to inspect outlier tasks, horizontal scrolling, and toggles for "Show Weekends" and "Show Completed".
        ![Calendar View](docs/screenshots/calendar.png)
    *   **Kanban Board:** Project-specific drag-and-drop interface with optimistic UI updates.
        ![Kanban Board](docs/screenshots/board.png)
    *   **List View:** Fast, high-density issue tracking with interactive column sorting (Priority, Status, Due Date, etc.) and overdue highlights.
        ![List View](docs/screenshots/list.png)
    *   **Global Timezone Support:** 🌍 Seamlessly manage tasks across different timezones. Users can set their preferred timezone in settings, and all dates/times (due dates, calendar views, overdue logic) automatically adjust to display correctly in their local time, while being stored as UTC.
*   **Visual Management:**
    *   **Smart Indicators:** Automatically highlights tasks that are **Overdue (Red)**, **Unassigned (Blue)**, or **Unscheduled (Amber)**.
    *   **Assignee Avatars:** See who is working on what at a glance.
*   **SSO & Email Integration:** 🔐
    *   **Single Sign-On:** Login seamlessly with **Google** or **Outlook**.
    *   **Auto-Project Creation:** On first login, Nimbus automatically creates a **"General"** project for you.
    *   **Email-to-Task Mastery:**
        *   **Automation:** Toggle automatic task generation in your User Settings. The background worker polls for emails from the last 7 days every 60 seconds and uses the default chat model (Gemma 3 4B via MLX) to extract structured tasks into your **General** project. Feedback few-shots and a one-step priority shift are included only when the email shares a phrase with a rated task. Due dates use the same shared `app.core.scheduling` path as AI Schedule: pin a bound written in the email, early days for urgent/high and time-sensitive content, phrase-matched Feedback, otherwise the lightest day in the 2-week sprint. The implementation uses lightweight header pre-fetching (to download only `Message-ID`, `Subject`, and `Date`) and matches them against database `AuditLog` records from the last 14 days to avoid double-processing already-read or already-processed emails. The full body is only fetched for new emails using atomic flagging (`BODY.PEEK`), preventing data loss during network or AI timeouts.
        *   **Fault-Tolerant Polling & Catch-Up:** Implements a 60-second per-command IMAP timeout (`IMAP4_SSL(timeout=60.0)`), immediate 3-second retry on connection drops, and automatic batch abort upon socket timeouts (`CommandTimeout`). The 7-day search window (`UNSEEN SINCE <7 days ago>`) ensures Nimbus automatically recovers and backfills all missed emails following multi-day token expirations or system downtime without slowing down on large mailboxes.
        *   **Transient vs. Permanent Error Classification & Auto-Retry:**
            *   **Transient Errors (`is_transient: true`):** Temporary network drops, IMAP connection timeouts, and provider 5xx HTTP gateway errors are classified as transient. The poller retries immediately once after a 3-second backoff, and the background worker retries automatically every 60 seconds. Emails encountering network drops remain `UNSEEN` in the mailbox and are automatically picked up on subsequent cycles.
            *   **Permanent Errors (`is_transient: false`):** Revoked OAuth tokens, missing refresh credentials, or expired client secrets are classified as permanent, requiring user SSO re-login. Corrupt payloads or unrecoverable database errors are flagged `\Seen` and logged to prevent infinite poison-pill retry loops.
        *   **Credential & Failure Observability:** Background token refresh failures, SSO login errors, IMAP authentication rejections, and connection drops are logged to `AuditLog` with 1-hour rate limiting per user. The Activity / Audit Logs modal visually flags transient retries (amber with `[Transient - Auto-Retrying]`) versus permanent failures (red with `[Permanent - Action Required]`). When the background worker successfully reconnects on a subsequent retry, an `Email Connection Restored` event (`email.connection_recovered`) is automatically recorded with a green indicator, giving clear visual confirmation of system self-healing.
        *   **SSL Handshake Resiliency & Fast Failure:** Enhanced IMAP connection tracking catches socket and TLS handshake exceptions (e.g., `SSLError: WRONG_VERSION_NUMBER` or gateway resets) immediately, avoiding 60-second blocking timeouts and eliminating unretrieved asyncio task exceptions.
        *   **Smart Filtering:** The AI is trained to **ignore marketing boilerplate**, unsubscribe links, and newsletter footers. It focuses exclusively on extracting real, actionable tasks from the email body.
        *   **Separation of Content & Summary:** Email-generated tasks store the complete raw email content in the task's **Description**, while saving the AI-extracted actionable insights directly into the **AI Summary** field (`IssueSummary`). Summary and Message-ID audit are written before embedding so a slow embed cannot leave duplicate tasks without a summary. Existing email tasks can be backfilled using `scripts/backfill_email_tasks.py` with flexible filtering (e.g. `--status todo --cutoff-time yesterday`).
        *   **HTML/CSS Sanitization:** Incoming emails and newsletters with complex HTML or corrupt plain-text stylesheets (`@media`, `@font-face`, etc.) are processed via `app.core.email_utils` to strip CSS/script blocks and extract clean, readable text descriptions.
        *   **Resilient Parsing:** Features a robust multi-stage parser that handles common AI formatting errors, including stripping trailing comments, supporting single-quoted "JSON" via `ast.literal_eval`, and manual brace-matching recovery.
        *   **Resilient Fallback:** If AI extraction fails or returns no tasks, Nimbus automatically creates a structured task with the full email body in **Description** and a concise notification in **AI Summary**, ensuring no important information is ever lost.
        *   **Manual Inbox:** Access your SSO inbox directly from the **sidebar (Inbox)**. To save bandwidth and improve performance, emails are only fetched when you click the **Refresh** button. Content is **persisted in memory**, so you can switch between views (e.g., Board or Calendar) and return to your inbox without losing your retrieved emails.
        *   **Bulk Task Creation:** Select one or multiple emails from your inbox using the visual checkboxes. Click the **+Task** button in the header to instantly convert all selected emails into structured tasks. This uses the same AI extraction engine as the automated poller but gives you full control over which items enter your workspace.


        *   **Smart Display:** Email subjects and sender names are automatically decoded from **RFC 2047 (MIME encoded-word)** format. This ensures that emojis and special characters (like smart quotes) in subject lines appear correctly as human-readable text.
        *   **Clean Snippets:** HTML-only emails are processed to show clean plain-text snippets, and all dates are displayed in your **configured timezone**.

        ![Email Inbox](docs/screenshots/email.png)



*   **Real-time Collaboration:** Live updates via WebSockets ensure your team is always in sync.
*   **Issue Management:**
    *   **Detail View:** Comprehensive modal for editing issues with quick actions ("Do Today", "Complete") for overdue tasks.
    *   **Persistent Preferences:** Remembers UI settings like the "Show Completed" and "Show Weekends" toggles across sessions.
*   **Role-Based Access:** Distinct views for Admins, Members, and Clients.
*   **Audit Logs:** Built-in auditing engine keeping track of workspace events (Project/Task CRUD), email automation, credential and connection failures, AI-driven scheduling, authentication, and file uploads. Captures entity titles, specific field-level changes, and detailed error descriptions for full operational visibility and accountability directly in the Activity / Audit Logs modal. ([View events list](docs/AUDITS.md))
*   **File Storage:** Secure attachment handling with MinIO (S3 compatible).

## 🛠️ Tech Stack

*   **Frontend:** Next.js 15 (Stable), Tailwind CSS, Shadcn/UI, React Query.
*   **Backend:** FastAPI (Python), SQLAlchemy (Async), Alembic.
*   **Database:** PostgreSQL with `pgvector`.
*   **Infrastructure:** Docker Compose, Redis, MinIO.
*   **AI:** MLX + `mlx-lm` (Llama 3.2 & 3.1, Apple Silicon), `sentence-transformers` (embeddings).

## 📦 Prerequisites

1.  **Docker & Docker Compose**
2.  **Node.js 18+ & npm**
3.  **Python 3.10+** (Required for MLX & Llama 3 support)
4.  **Apple Silicon Mac** (M1/M2/M3/M4) — required for MLX inference

## 🏃‍♂️ Quick Start

### 1. Start Infrastructure
Run the database, Redis, and MinIO services:
```bash
docker compose up -d
```

### 2. Backend Setup
```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Run Migrations
alembic upgrade head

# Start API Server (includes integrated Background Worker)
uvicorn app.main:app --reload --port 8100
```
API Documentation: `http://localhost:8100/docs`

> [!IMPORTANT]
> **Native macOS Requirement:** Because MLX is Apple Silicon exclusive (requiring direct Apple GPU access), the `backend` **must** run natively on your macOS host. Running it inside a Linux Docker container will cause MLX imports to fail. Accordingly, the Docker configuration is reserved strictly for database, Redis, and MinIO storage infrastructure.


### 3. Frontend Setup
```bash
cd frontend
npm install
PORT=3100 npm run dev
```
App: `http://localhost:3100`
If port 3100 is in use, pick another port (e.g. `PORT=3101`).

### 4. Running Tests

#### Backend Test Suite (pytest)
```bash
cd backend
./venv/bin/pytest
```

#### Frontend Test Suite
```bash
cd frontend
npm test
```

### 5. Interactive Port Diagnostics
To quickly verify that all Nimbus services are running on their correct ports and identify any port conflicts with other processes on your machine, simply run:
```bash
make ports
```
This prints a clean, real-time diagnostic dashboard directly in your terminal, showing which ports are `ACTIVE` (with their Process IDs and process names) or `FREE` (ready to use).

### 6. Stopping the Application
To stop all running frontend, backend services, and Docker infrastructure containers (db, redis, minio) in one command, run:
```bash
make stop
```


## 🧠 AI Configuration

### MLX + Local Inference
AI runs entirely on-device via **MLX** on Apple Silicon — no external server required. Models are downloaded automatically from Hugging Face on first use.

**Default models** (configurable via env vars):

| Env Var | Default | Purpose |
|:---|:---|:---|
| `MLX_CHAT_MODEL` | `mlx-community/gemma-3-4b-it-4bit` | Planning, triage, summary, email extraction, and other chat completions |
| `MLX_FAST_MODEL` | `mlx-community/Llama-3.2-1B-Instruct-4bit` | Fast fallback model if primary generation fails |
| `MLX_BASE_URL` | (unset) | Optional OpenAI-compatible `mlx_lm.server` (e.g. `http://localhost:8080/v1`). When set, chat runs on that process instead of loading a second copy of the weights. |
| `EMBEDDING_MODEL` | `nomic-ai/nomic-embed-text-v1` | Semantic search embeddings |
| `HF_TOKEN` | (optional) | Set this to your Hugging Face token to enable higher rate limits and faster downloads. |

To override these defaults, set `MLX_CHAT_MODEL` or `MLX_FAST_MODEL` in your `backend/.env` file.

> **Note:** MLX only runs natively on macOS with Apple Silicon. Inside the Linux Docker container, MLX is not available (as the C++ library is macOS exclusive). Consequently, standard MLX chat completions will fail with a descriptive ModuleNotFoundError if run inside the container. For full GPU performance and MLX chat features, you should run the backend natively on your host Apple Silicon Mac (using `make backend` or `make run`). Inference will still run locally via `sentence-transformers` on CPU inside the container for vector embeddings.

To test AI features:
1.  **Planner:** Click "AI Plan" in the header and type your project thoughts.
2.  **Schedule:** Go to "Calendar" tab and click "AI Schedule" to organize your week.
3.  **Search:** Click "Smart Search..." and find issues by meaning.
4.  **Triage Labels (API):** `POST /api/v1/ai/triage` with `issue_id` to persist labels.
5.  **Similar Issues:** In Create Issue, use "Find Similar".
6.  **Summary:** In Issue Detail, click "Generate Summary".
7.  **Feedback:** In Issue Detail, under Due Date, open **Feedback** to rate schedule/priority (improves future scheduling).
7.  **AI Filters:** In List view, use the AI filter input.
8.  **Client Update:** In project header, click "Client Update".
9.  **Dependencies:** In Issue Detail, click "Detect Dependencies".

## 🔌 MCP Server (Calendar & Tasks)
Nimbus features a built-in **Model Context Protocol (MCP)** server, enabling external AI assistants to directly manage your calendar and sprint plan. This integration allows AI tools to:

- **Sync Schedules**: Fetch all tasks with due dates to provide a comprehensive view of your upcoming week.
- **Manage Deadlines**: Update task timelines and schedule new items directly from your AI's chat interface.
- **Detailed Metadata**: Access full task descriptions, priority levels, and project assignments for better context.

### Connection Info
To connect an external tool, point your MCP client to the **SSE (Server-Sent Events)** endpoint:
`http://localhost:8100/mcp/sse`

### Available Tools
- `list_calendar_events`: Fetches a list of all scheduled tasks within a timeframe.
- `get_task_details`: Retrieves full metadata for a specific task ID.
- `schedule_task`: Updates the due date of an existing task.
- `create_calendar_task`: Adds a new task with an optional deadline and project name (defaults to 'General').
- `search_tasks`: Finds relevant tasks using natural language semantic search.
## 🔧 Troubleshooting & Utilities

### Python Compatibility
The backend is compatible with **Python 3.9+**. If you are running tests on Python 3.9, the `mcp` library (which requires 3.10) is automatically mocked to allow the core test suite to pass.

### GPU Out Of Memory (OOM) on macOS
Local AI completion uses the Apple Silicon GPU via MLX. If you hit a `std::runtime_error: [METAL] Command buffer execution failed: Insufficient Memory` error:
- **Cache Clearing:** The AI generation pipeline automatically clears the Metal memory cache (`mlx.core.metal.clear_cache()`) after each completion.
- **Worker Resilience:** The background worker is run inside an auto-restart loop in the `Makefile`. If it exits or crashes, it automatically restarts after 5 seconds to clear stale memory allocations and resume work.
- **Worker Timeout Safety:** Long-running periodic jobs like email polling are wrapped in a 120-second timeout to prevent the worker from hanging indefinitely on silent network connection drops. If a job times out, it is aborted and logged, freeing the worker to process subsequent queued tasks.



## 📚 Documentation


*   [Product Requirements (PRD)](docs/PRD.md)
*   [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
*   [API Specification](docs/API_SPEC.md)
*   [AI Architecture](docs/AI_ARCHITECTURE.md)
*   [UX Design](docs/UX_Design.md)
*   [Deployment Guide](docs/DEPLOYMENT.md)
*   [Audit Logs Reference](docs/AUDITS.md)

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
