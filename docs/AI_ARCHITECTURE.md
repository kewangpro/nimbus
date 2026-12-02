# AI Architecture: Nimbus (Local AI + Email Intelligence)

## 1. Overview
The AI layer is **additive** — the core project management system works without it. Intelligence is applied asynchronously using **local LLMs via MLX on Apple Silicon**, ensuring complete privacy and zero inference cost. Long-running AI tasks are processed by a Redis-backed background worker.

Email intelligence is powered by the same AI pipeline: incoming emails are parsed and structured by the default chat model into tasks, using the user's IMAP inbox via XOAUTH2. Sprint day placement is **deterministic** (`app.core.scheduling`) — shared by email create and AI Schedule — and improves from per-user **Feedback** preferences without fine-tuning model weights.

```mermaid
flowchart LR
  subgraph chat [Chat LLM via MLX]
    direction LR
    plan[AI Plan]
    triage[Triage]
    summary[Summary]
    emailExtract[Email extract]
    filters[NL filters]
  end
  subgraph place [Shared placement]
    direction LR
    resolve[resolve_task_due_date]
    placeFn[place_on_sprint]
    resolve --> placeFn
  end
  subgraph learn [Feedback learning]
    direction LR
    btn[Issue Feedback]
    table[task_feedback]
    prefs[User.preferences]
    btn --> table --> prefs
  end
  emailExtract --> resolve
  scheduleBtn[AI Schedule] --> resolve
  plan -.-> resolve
  prefs --> placeFn
  prefs --> emailExtract
  prefs --> triage
```

---

## 2. Models & Providers

| Model | Purpose | Library | Config Variable |
|:---|:---|:---|:---|
| `mlx-community/gemma-3-4b-it-4bit` | Default primary model: planning, triage, summary, email extraction, and other chat completions (sprint day placement uses shared `app.core.scheduling`, not chat) | `mlx-lm` (Apple Silicon GPU) | `MLX_CHAT_MODEL` |
| `mlx-community/Llama-3.2-1B-Instruct-4bit` | Fast fallback model if primary generation fails | `mlx-lm` (Apple Silicon GPU) | `MLX_FAST_MODEL` |
| `nomic-ai/nomic-embed-text-v1` | Issue embeddings for semantic search | `sentence-transformers` | `EMBEDDING_MODEL` |

Models are downloaded from Hugging Face on first use and cached locally. Use `HF_TOKEN` in your environment to enable higher rate limits. The chat models are configurable via the `MLX_CHAT_MODEL` and `MLX_FAST_MODEL` env vars; the embedding model via `EMBEDDING_MODEL`.

---

## 3. Data Schema (pgvector)

**Issue embeddings** (semantic search):
```sql
CREATE TABLE issue_embeddings (
    issue_id UUID PRIMARY KEY REFERENCES issues(id) ON DELETE CASCADE,
    embedding vector(768),  -- nomic-embed-text dimensions
    content_hash VARCHAR(64),
    last_updated TIMESTAMP DEFAULT NOW()
);
```

**Issue summaries** (cached to avoid regeneration):
```sql
CREATE TABLE issue_summaries (
    issue_id UUID PRIMARY KEY REFERENCES issues(id) ON DELETE CASCADE,
    summary TEXT NOT NULL,
    next_steps TEXT NOT NULL,
    content_hash VARCHAR(64) NOT NULL,
    last_updated TIMESTAMP DEFAULT NOW()
);
```

**Issue dependencies** (directed links):
```sql
CREATE TABLE issue_links (
    issue_id UUID NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
    depends_on_id UUID NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
    PRIMARY KEY (issue_id, depends_on_id)
);
```

**Task feedback** (explicit schedule/priority ratings from the issue detail modal):
```sql
CREATE TABLE task_feedback (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    issue_id UUID NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
    schedule_rating VARCHAR NOT NULL,  -- ok | too_late | too_early | unset
    priority_rating VARCHAR NOT NULL, -- ok | too_high | too_low | unset
    comment TEXT,
    context JSONB,                    -- snapshot: due_date, priority, source, placement_reason, ...
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (user_id, issue_id)
);
```

**User preferences** (aggregated learning state on `users.preferences` JSONB): `schedule.topic_rules` (phrases from the rated title, plus that task's schedule and priority rating), `examples[]`, `feedback_count`. A rating applies only when later text contains one of those phrases. Dates come from the task text, not from a holiday list.

---

## 4. AI Feature Implementation

### 4.1 Auto-Triage
*   **Input:** Issue `title` + `description`.
*   **Output:** Suggested `priority` (`URGENT`, `HIGH`, `MEDIUM`, `LOW`).
*   **Trigger:** Wand (🪄) button in Create Issue dialog.
*   **Learning:** Few-shots from `User.preferences.examples` are appended only when the new title and description share a phrase with a rated task. A matching "too high" or "too low" rating also shifts the suggested priority by one step.

### 4.2 AI Project Planner
*   **Input:** Unstructured natural language plan.
*   **Output:** JSON array of `PlannedIssue` objects with `title`, `description`, `priority`, and `due_date`.
*   **Scheduling:** Distributes tasks across the next 5 business days (Mon-Fri), respecting existing load.

### 4.3 AI Scheduler
*   **Shared placement (`app.core.scheduling`):** Same engine as new-email task dating — `resolve_task_due_date` / `place_on_sprint` (with `placement_reason`). Content deadlines and lightest-day load balancing apply identically on create and on Schedule. Time-sensitive content without a pinable deadline (e.g. upcoming earnings calendars) prefers the first two weekdays instead of landing late in the sprint.
*   **Input:** Open (non-done, non-canceled) issues that are unscheduled, scheduled for today/future, or mis-scheduled far in the future. Uses title, description/AI summary, and priority (not a separate chat completion for day buckets).
*   **Constraint:** Overdue tasks (due before today) are **excluded** from the rescheduling pool.
*   **Output:** Optimized `due_date` for every issue in the pool.
*   **Logic:**
    *   **Capacity:** Scalable to **150 tasks**, processed in batches of 20 for progress commits.
    *   **Content Deadlines:** A date the text treats as a bound is pinned to that sprint weekday (or the previous weekday when it falls on a weekend). Examples: "submit by 2026-10-15", "ends Friday, December 4", "through Jan 31, 2027", "valid through November 28, 2026", "next 3 days", "within 48 hours". The end of a "from … to …" range is the bound. Newsletter publication dates and bare calendar lists are not pinned. A bound within the last 14 days schedules that task on the soonest sprint day; an older date is ignored. A bound after the sprint leaves the task on normal balance, because every sprint day is already before it.
    *   **Time-Sensitive Early Placement:** Without a pinable deadline, urgent/high priority and time-sensitive content (e.g. upcoming earnings calendars, reminders, near/past event `MM/DD` dates) prefer the first two weekdays so they do not land late in the sprint.
    *   **Learned preferences:** Each rating is stored as phrases from that task only. "Too late" pulls matching text earlier; "too early" pushes matching text later; "too high" / "too low" shift priority one step for matching text. Unrelated tasks are unchanged. Few-shots are added to email extract and triage only when the new text shares a phrase with the example.
    *   **Total Sprint Balance:** Tasks without a deadline, time-sensitive flag, or matching topic rule go to the lightest weekday across the full 10-day sprint. Far-future and unscheduled tasks are placed first.
    *   **Live UI Updates & Sprint Bounding:** The frontend polls `GET /issues/` every 4 seconds while the schedule request is in-flight. The sprint view is bounded to a 2-week window with an indicator for tasks outside the plan.
    *   **Real-Time Progress Endpoint:** Exposes `GET /api/v1/ai/schedule/progress` returning `{ "status": "idle" | "running" | "done", "processed": int, "total": int, "percent": int }` polled every 750ms by the frontend.
    *   **Provenance:** AI Schedule audits include `previous_due_date`, `new_due_date`, and `placement_reason` (`pinned_deadline` | `prefer_early` | `load_balance`).

```mermaid
flowchart LR
  start[Content + priority + prefs] --> deadline{In-sprint bound date?}
  deadline -->|yes| pin[Pin weekday pinned_deadline]
  deadline -->|no| early{Prefer early?}
  early -->|yes| earlyDays[First 2 weekdays prefer_early]
  early -->|no| pool[Lightest in pool load_balance]
  pin --> due[due_date]
  earlyDays --> due
  pool --> due
```

### 4.3.1 Task Feedback Learning Loop
*   **UI:** Issue detail modal — **Schedule & priority feedback** block under Due Date (separate from Complete and AI Summary).
*   **Capture:** **Feedback** button → `POST /feedback/task` (upsert per user+issue) with `schedule_rating` / `priority_rating`, optional comment, and a context snapshot (due date, priority, source, last AI placement meta).
*   **Aggregate:** On write, recompute `User.preferences` topic rules from each rated title. Schedule and priority ratings are stored on those phrases. There is no global rate and no named-holiday calendar.
*   **Apply:** `place_on_sprint` honors a matching topic rule and leaves other tasks on the full sprint. Mentioned dates in the task text are pinned whether or not the user has rated that task. Email extraction and `/ai/triage` append few-shots only for matching phrases, and apply a one-step priority shift only for a matching priority rating.
*   **APIs:** `POST /feedback/task`, `GET /feedback/task/{issue_id}`.

```mermaid
flowchart LR
  modal[Issue detail Feedback] -->|POST /feedback/task| upsert[Upsert task_feedback]
  upsert --> agg[recompute User.preferences]
  agg --> sched[place_on_sprint]
  agg --> prompts[Email + triage few-shots]
```

### 4.4 Semantic Search
*   **Input:** User query string.
*   **Output:** Issues ranked by `pgvector` cosine distance (`<=>`) to the query embedding.

### 4.5 Similar Issues
*   **Input:** Draft issue title + description.
*   **Output:** Top N nearest issues (excluding the issue being created).
*   **Use case:** Duplicate detection during issue creation.

### 4.6 Issue Summaries
*   **Input:** Issue `title` + `description`.
*   **Output:** `summary` + `next_steps[]`, cached by content hash to avoid redundant API calls.

### 4.7 Natural Language Filters
*   **Input:** Free-text query (e.g. "high priority overdue tasks").
*   **Output:** Structured filter object (`status`, `priority`, `overdue`, `unscheduled`, etc.).

### 4.8 Client Update Drafts
*   **Input:** All issues in a project.
*   **Output:** Weekly status update narrative for client-facing communication.

### 4.9 Dependency Extraction
*   **Input:** Issue + candidate list of related issues.
*   **Output:** List of issues that the given issue depends on.
*   **Storage:** Persisted in `issue_links` table.

### 4.10 Email Task Extraction
*   **Input:** Email `subject` + `body` snippet.
*   **Output:** A structured task containing `title`, `summary`, `priority`, and optional `due_date`.
*   **Content Separation & Sanitization:**
    *   **Task Description:** Stores the original email body to preserve full email context. All emails pass through `app.core.email_utils.extract_email_body_from_message` to strip `<style>`/`<script>` blocks, normalize whitespace, and detect/recover readable text from emails that dump CSS stylesheets into plain text.
    *   **AI Summary (`IssueSummary`):** Stores the AI-generated concise summary and key takeaways, which is linked to the issue and immediately rendered under the **AI Summary** section in the UI.
*   **Prompting Strategy:** Uses an advanced system prompt with explicit **negative constraints** (ignore boilerplate, marketing footers, "Unsubscribe" links) and **few-shot examples** of both actionable tasks and non-actionable advertisements (which should return `{}`).
*   **Due Date Extraction Policy:** The model suggests `due_date` only for a clear actionable deadline. Final dating uses shared `app.core.scheduling`, which pins a date the email itself treats as a bound ("ends December 4", "through November 28", "submit by July 15", "next 3 days", "within 48 hours") and ignores publication dates and bare calendar lists. A bound within the last 14 days is placed on the soonest sprint day; an older date is ignored. Time-sensitive content with no such date prefers early weekdays. Feedback never invents a date; it only moves tasks that share a phrase with the rated task.
*   **Learned few-shots:** Examples are appended only when the new email shares a phrase with a rated task. A matching "too high" or "too low" rating also shifts the extracted priority by one step.
*   **Parsing Resilience:**
    *   **Level 1:** Standard JSON parse after pre-cleaning (removing markdown code blocks and trailing comments).
    *   **Level 2:** Fallback to `ast.literal_eval` to handle AI-generated "JSON" that uses single quotes.
    *   **Level 3:** Regex-based block extraction (handles conversational filler before/after JSON).
    *   **Level 4:** Manual brace-matching parser for partial or multiple JSON objects.
*   **Validation:** Every extracted task is validated for required fields (`title`) and sanitized before database insertion.
*   **Fallback Mechanism:** If all AI parsing levels fail, the system falls back to creating a single task with the title `Auto-Task: <Subject>`, the full email body as the description, and a concise summary (`Auto-created task from email: <Subject>`) in `IssueSummary`. This ensures zero data loss while consistently maintaining content and summary separation.
*   **Used by:** Both manual inbox task creation and automatic background email polling.


---

## 5. Email Integration Architecture

### IMAP Connection
*   **Library:** `aioimaplib` (async IMAP client).
*   **Auth:** XOAUTH2 using the user's SSO `oauth_access_token`.
*   **Timeout & Fault Tolerance:** Configured with a 60.0s command timeout (`IMAP4_SSL(timeout=60.0)`). Connection tasks are actively monitored to fast-fail TLS/TCP handshake errors (such as `SSLError: WRONG_VERSION_NUMBER`), preventing unretrieved asyncio task exceptions in uvloop and eliminating 60s blocking hangs. Transient connection drops trigger an immediate 3-second retry before reporting.
*   **Token Refresh & Error Observability:** Tokens are checked before every IMAP connection. If expired (within 5 minutes), they are refreshed automatically via the provider's token endpoint. If IMAP `AUTHENTICATE XOAUTH2` returns `NO` (common with a stale-but-unexpired Outlook access token), the poller invalidates the token expiry, refreshes, reconnects, and retries IMAP once in the same cycle. `email.auth_failed` is logged only if that retry still fails. Refresh failures, IMAP auth failures after retry, or connection failures are logged to `AuditLog` (throttled to at most 1 entry per hour per user). When a subsequent poll successfully connects and authenticates after `email.connection_failed` or `email.auth_failed`, an `email.connection_recovered` event is recorded.
*   **Transient vs. Permanent Error Classification:**
    *   **Transient Failures (`is_transient: true`):** IMAP connection timeouts, socket drops, SSL handshake errors, and provider 5xx HTTP gateway errors are classified as transient. The message remains `UNSEEN` in the mailbox and is excluded from `processed_ids`, guaranteeing automatic retry on the next 60-second polling cycle.
    *   **Permanent Failures (`is_transient: false`):** HTTP 400/401 OAuth rejections (`invalid_client`, `invalid_grant`) and unrecoverable payload/DB parsing errors are classified as permanent. Failed email payloads are marked `\Seen` and recorded in `AuditLog` (`email.task_creation_failed`) to isolate poison pills and prevent infinite retry loops.

### IMAP Search (Outlook Compatibility)
*   `aioimaplib`'s `imap.search()` injects a `CHARSET UTF-8` header automatically. Outlook rejects this with `NO [BADCHARSET (US-ASCII)]`.
*   **Fix:** Use `imap.protocol.execute(Command("SEARCH", tag, criteria))` directly to send raw ASCII-compatible IMAP commands, identical to how `AUTHENTICATE` is handled.

### Email Body Decoding
*   `imap.fetch()` returns the email body as `bytearray` (Outlook) or `bytes` (Gmail).
*   **Fix:** `isinstance(data, (bytes, bytearray))` check before calling `.decode()`.

### Polling Flow
1. Background worker enqueues a poll job every 60 seconds if not already pending in Redis.
2. Query all users with `oauth_access_token IS NOT NULL AND email_automation_enabled = TRUE`.
3. For each user:
   - Refresh token if needed (logging errors to `AuditLog` with `error_class` if refresh fails).
   - Connect to IMAP over SSL with 60s timeout (auto-retry after 3s on transient network drops).
   - Search `UNSEEN SINCE <7 days ago>` (falling back to `UNSEEN`) to ensure fast sub-4-second mailbox scans while guaranteeing catch-up after multi-day outages or credential updates.
   - Query `AuditLog` for `email.%` actions in the last 14 days to build a set of processed `Message-ID`s (preventing boundary duplicates).
4. For each email found:
   - Fetch only lightweight headers (`Message-ID`, `Subject`, `Date`) first to extract the unique `Message-ID`.
   - If the `Message-ID` is in the processed set, skip it immediately.
   - If new: fetch the full body → extract task with `email_processor` (including user preference few-shots) → resolve due date via shared `app.core.scheduling` → create issue in user's "General" project (embedding deferred) with original email body as `description` and AI summary stored in `IssueSummary` → write `email.task_created` with `Message-ID` → mark as read (`\Seen`) → then generate the vector embedding. Deferring the embed avoids poll timeouts that previously left duplicate issues without summaries.
   - Filtered non-actionable emails (`email.ignored`) and permanent processing errors (`email.task_creation_failed`) mark the email `\Seen` and write to `AuditLog` to prevent future re-processing and isolate poison pills.
   - Transient network/timeout errors during message processing leave the email `UNSEEN` and abort the remaining batch, allowing the 60-second worker to automatically retry.

```mermaid
flowchart LR
  poll[Poll UNSEEN 7d] --> hdr{Message-ID new?}
  hdr -->|seen| skip[Skip]
  hdr -->|new| body[Fetch body]
  body --> extract[email_processor + few-shots]
  extract -->|empty| ignore[email.ignored]
  extract -->|task| place[resolve_task_due_date]
  place --> create[Create issue + summary]
  create --> audit[email.task_created + Seen]
  audit --> embed[Embedding]
```


---

## 6. Controls & Performance
*   **Async:** All AI calls run in a single-worker `ThreadPoolExecutor` wrapped with `asyncio.run_in_executor` — non-blocking to the FastAPI event loop. MLX requires sequential GPU access, hence `max_workers=1`.
*   **Lazy loading:** Models are loaded on first inference call and kept in memory for the process lifetime. Set `MLX_BASE_URL` (e.g. `http://localhost:8080/v1`) to use a shared `mlx_lm.server` instead of loading chat weights in the Nimbus process.
*   **Debounce:** UI updates are immediate (optimistic); vector updates happen on save.
*   **Scheduler Scaling:** Task auto-scheduling scales up to 150 tasks via shared `app.core.scheduling` placement (no chat completion for day buckets), committed in 20-task batches for progress UI.
*   **Context Window:** Completion calls use a `max_tokens` limit of **4096** (increased from 2048) to support large structured outputs (planner, triage, summaries).
*   **Fallback:** If inference fails (e.g. model not yet downloaded), AI endpoints return HTTP 500. No keyword fallback — treat AI features as optional.
*   **Consolidated Background Jobs:** Embedding backfills and email polling run via an integrated async worker task inside the main FastAPI process to minimize memory footprint.
*   **Caching:** Issue summaries are content-hash cached; regenerated only when issue content changes.
*   **Memory Management:** The system releases unused Metal GPU memory after each generation by calling `mlx.core.metal.clear_cache()`. This minimizes unified memory fragmentation and prevents OutOfMemory errors in the persistent backend process.
---

## 7. External AI Integration (MCP)
Nimbus implements a **Model Context Protocol (MCP)** server via the `FastMCP` framework. This allows external AI assistants (like Claude) to securely access and modify the user's project data.

### Tools Provided:
| Tool | Purpose |
|:---|:---|
| `list_calendar_events` | Fetch tasks within a timeframe, sorted by due date. Excludes completed items. |
| `search_tasks` | Executes natural language semantic search against the vector database. |
| `create_calendar_task` | Create new issues with dynamic project selection support. |
| `schedule_task` | Update task deadlines. |
| `get_task_details` | Retrieve full issue metadata. |

### Transport:
*   **Protocol:** SSE (Server-Sent Events).
*   **Endpoint:** `/mcp/sse` (Mounted within the main FastAPI application).

### Security:
*   Currently uses environment-based user lookup (`NIMBUS_USER_EMAIL`) for MCP context.
*   Strictly filters data by `owner_id` to ensure isolation.
