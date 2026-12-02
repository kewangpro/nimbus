# Implementation Plan: Nimbus (FastAPI + Next.js)

## Overview
**Strategy:** "Core Mechanics First." Build a lightning-fast, real-time project management tool first. AI and integrations are layered on top once the core UX is validated.

### Tech Stack
*   **Frontend:** Next.js 15 (Stable), Tailwind CSS, Shadcn/UI, React Query.
*   **Backend:** FastAPI, SQLAlchemy (Async), Alembic, Redis.
*   **Database:** PostgreSQL 16 with `pgvector`.
*   **Infrastructure:** Docker Compose, MinIO.
*   **AI (Local):** MLX + `mlx-lm` (Gemma 3, Apple Silicon), `sentence-transformers` (nomic-embed-text-v1).

---

## Phase 1: Foundation ✅
**Goal:** Working monorepo with secure Auth and Database connections.
*   [x] Scaffold `frontend/` and `backend/` directories.
*   [x] Dockerize Postgres, Redis, MinIO.
*   [x] FastAPI setup + Alembic migrations.
*   [x] Next.js setup + Shadcn/UI.
*   [x] OAuth2 auth endpoints + login UI.

---

## Phase 2: Core UX — The "Linear" Experience ✅
**Goal:** App must feel instant. Validation before adding complexity.
*   [x] CRUD for Issues (title, description, status, priority).
*   [x] API response times < 50ms for reads.
*   [x] Kanban Board with `@hello-pangea/dnd` (60fps drag-and-drop).
*   [x] Optimistic UI via React Query mutations.
*   [x] WebSocket real-time sync (multi-user).
*   [x] List View with sortable columns and keyboard navigation.

---

## Phase 3: Intelligence Layer (Local AI) ✅
**Goal:** Additive AI using local MLX — no cloud dependence.
*   [x] `pgvector` enabled in Docker.
*   [x] Auto-embedding on issue create/update (`nomic-ai/nomic-embed-text-v1` via sentence-transformers).
*   [x] **Auto-Triage:** Priority suggestions (Gemma 3 via mlx-lm).
*   [x] **Semantic Search:** Vector cosine distance queries.
*   [x] **Similar Issues:** Duplicate detection during creation.

---

## Phase 4: Expansion ✅
*   [x] MinIO file attachment support.
*   [x] Client Portal (restricted, read-only external view).

---

## Phase 5: Advanced AI & Planning ✅
*   [x] **AI Project Planner:** Break down natural language into structured issues.
*   [x] **AI Scheduler:** Redistribute open tasks (unscheduled, scheduled for today/future, or mis-scheduled far future) across next 10 business days via shared placement (`resolve_task_due_date` — content deadlines, time-sensitive early placement, lightest-day balance, topic-specific Feedback rules), in progress batches of 20, scalable to 150 tasks. Calendar updates live every 4s during the run. **Overdue tasks are skipped to prevent automatic rescheduling.**
*   [x] **Sprint Calendar:** Visual per-user 2-week sprint timeline with drag-and-drop rescheduling, bounding to 14 days max to avoid timeline sprawl, with quick indicator for tasks scheduled beyond the sprint.
*   [x] **AI Summary:** Per-issue summary with next steps (cached by content hash).
*   [x] **AI Filters:** Natural language to structured issue filters (List View).
*   [x] **Client Update Drafts:** Weekly status summaries for each project.
*   [x] **Dependency Detection:** Identifies and stores issue-to-issue dependencies.

---

## Phase 6: Refinement & Polish ✅
*   [x] Calendar range auto-expands to show all relevant tasks (min 5 days).
*   [x] AI Scheduler strictly respects business days (Mon-Fri only).
*   [x] "Show Weekends" toggle persisted in local storage.
*   [x] Overdue task indicators (red) across Board, List, and Calendar.
*   [x] "Do Today" and "Complete" quick actions in Issue Detail modal.
*   [x] Global timezone support (user-configurable, stored as UTC).

---

## Phase 7: Multi-Project Workspace ✅
*   [x] `Project` entity + `issues.project_id` FK.
*   [x] Persistent sidebar navigation.
*   [x] My Calendar is global (all projects, current user's tasks).
*   [x] Board/List filtered by selected project.
*   [x] Assignee avatars, due date picker, visual signal system (overdue / unassigned / unscheduled).

---

## Phase 8: AI Enhancements ✅
*   [x] Similar Issues endpoint and UI integration.
*   [x] Issue Summary with background caching and invalidation.
*   [x] AI Filters for List View.
*   [x] Client Update drafts.
*   [x] Dependency extraction and persistence.

---

## Phase 9: SSO & Email Integration ✅
**Goal:** Streamline authentication and automate task ingestion from personal email.

### 9.1 SSO Authentication
*   [x] OAuth2 flows for Google (Gmail) and Microsoft (Outlook).
*   [x] User model with `oauth_provider`, `oauth_access_token`, `oauth_refresh_token`, `oauth_token_expires_at`.
*   [x] Auto-refresh token on expiry.
*   [x] Social login buttons on the frontend.

### 9.2 Auto-Project Setup
*   [x] On first login, automatically create a **"General"** project.
*   [x] "General" project is the designated target for all tasks, including those generated from email.

### 9.3 Email Inbox (Manual)
*   [x] `GET /email-oauth/inbox` — Fetches the last 3 days of emails via IMAP/XOAUTH2.
*   [x] Outlook compatibility: uses raw `imap.protocol.execute(Command("SEARCH", ...))` to bypass `aioimaplib`'s UTF-8 charset injection.
*   [x] Fetch response handles `bytearray` (Outlook) and `bytes` (Gmail) for email body.
*   [x] `POST /email-oauth/create-task-from-email` — AI-powered manual task creation. Auto-assigned to user.
*   [x] Manual Inbox Refresh: Emails are only fetched on-demand (Refresh button) to save bandwidth.
*   [x] RFC 2047 subject/from decoding: `=?utf-8?B?...?=` encoded headers decoded to readable text.
*   [x] HTML snippet stripping: regex strips HTML tags from marketing emails; prefers `text/plain` part.
*   [x] Timezone-aware email dates: displayed in the user's configured timezone via `formatInTimezone()`.

*   [x] "View Inbox" button in the header opens an inbox modal.

### 9.4 Email Automation (Background Polling)
*   [x] `email_automation_enabled` toggle in User Settings (checkbox).
*   [x] Background worker polls every 60 seconds for emails from the last 3 days, using lightweight header-fetching and Message-ID database audit logs to check if they were already processed.
*   [x] `email_processor.extract_task()` extracts title, summary, priority, and deadline using Gemma 3 via MLX.
*   [x] Clean content separation: raw email body is saved to `issue.description`, while AI analysis is saved to `IssueSummary` and rendered in the modal's AI Summary section.
*   [x] HTML/CSS sanitization & CSS dump recovery: `app.core.email_utils` strips `<style>` and `<script>` blocks, normalizes whitespace, and detects/recovers readable text from marketing newsletters.
*   [x] Backfill utility (`scripts/backfill_email_tasks.py`) supporting `--status <todo|active|done|all>` and `--cutoff-time <yesterday|today|YYYY-MM-DD|relative>` alongside `--summaries-only` and `--fetch-bodies`.
*   [x] Created tasks are assigned to the inbox owner and placed in their "General" project.
*   [x] Graceful fallback: if `UNSEEN SINCE <date>` fails, retries with `UNSEEN` only.

### 9.5 Cleanup & Quality
*   [x] Removed legacy `EmailSettings` model, schemas, CRUD, and per-project settings UI.
*   [x] Removed obsolete debug scripts (`check_db_state.py`, `cleanup_data.py`, etc.).
*   [x] Fixed stale `EmailProvider` enum references and `.value` calls in `auth.py`.
*   [x] Added `crud_user` and `crud_project` imports to `auth.py`.
*   [x] Updated all test mocks to match new IMAP search protocol.
*   [x] Python 3.9 Compatibility: Mocked `mcp` in `conftest.py` and handled type union syntax for compatibility.
*   [x] Cleanup utility: `scripts/fix_encoded_titles.py` for retroactive title fixing.
*   [x] **All 87 tests passing with robust coverage expansion (reaching 70% overall).**

---

## Phase 10: Reliability & Auditing ✅
**Goal:** Harden the system for production and ensure operational visibility.

*   [x] **Atomic Email Polling:** Use `BODY.PEEK` and explicit flagging to prevent email loss.
*   [x] **Expanded Audit Logging:** Track authentication (SSO login), user profile updates, manual email-to-task creation, AI backfill jobs, and file uploads.
*   [x] **Detailed Auditing (Titles & Changes):** Every log entry captures the entity title/name (e.g., Issue Title) and tracks specific field-level changes (e.g., `status`, `priority`) during updates.
*   [x] **Enhanced Documentation:** Updated `AUDITS.md` and `README.md` with detailed action references and data structure info.

---

## Phase 11: System Resilience & Optimization ✅
**Goal:** Ensure the system recovers gracefully from infrastructure failure.

*   [x] **Worker Reconnection:** Implemented error handling and retry loops in the background worker for Redis/Postgres connection drops.
*   [x] **Job Idempotency:** Added a check to prevent redundant periodic jobs (e.g., email polling) from accumulating in the queue when the worker is offline.
*   [x] **Improved Monitoring:** Added standard logging commands and monitoring guides to `README.md` and `DEPLOYMENT.md`.

---

## Phase 12: External AI Integration (MCP) ✅
**Goal:** Enable external AI assistants (e.g., Claude Desktop) to directly manage Nimbus data via the Model Context Protocol.

*   [x] **FastMCP Server:** Integrated `FastMCP` into the FastAPI backend.
*   [x] **SSE Transport:** Mounted MCP at `GET /mcp/sse` for standard cross-tool connectivity.
*   [x] **Calendar Tools:** Implemented `list_calendar_events` (with chronological sorting and timeframe windowing) and `schedule_task`.
*   [x] **Task Management Tools:** Implemented `create_calendar_task` (with dynamic project selection) and `get_task_details`.
*   [x] **Semantic Search Tool:** Exposed `search_tasks` to allow external AIs to find issues using the local vector database.
*   [x] **Robust Error Handling:** Comprehensive try-except blocks with actionable feedback for AI self-correction.
*   [x] **Automated Testing:** Dedicated test suite (`tests/test_mcp_server.py`) with enhanced mocking for Python 3.9 compatibility.

---

## Phase 13: Email Processor Refinement & JSON Robustness ✅
**Goal:** Reduce noise from automated email tasks and ensure valid JSON extraction even with smaller local models.

*   [x] **Negative Prompting:** Updated system prompt to explicitly ignore boilerplate links (Unsubscribe, More Info, Help Center).
*   [x] **Few-Shot Advertising Filtering:** Added examples of marketing emails returning an empty list `[]` to guide the AI.
*   [x] **JSON Pre-cleaning:** Automated stripping of markdown blocks and trailing comments (e.g., `#` or `//`) from AI responses.
*   [x] **Single-Quote Fallback:** Implemented `ast.literal_eval` to handle AI-generated single-quoted dictionaries.
*   [x] **Strict Validation:** Only processes items that include a valid `title` key, filtering out conversational noise.
*   [x] **Bulk Creation Stability:** Fixed Pydantic validation error by sanitizing `"null"` strings in the `due_date` field.

---

## Phase 14: Scheduler Intelligence Optimization ✅
**Goal:** Improve scheduling accuracy and backlog handling (historical LLM day-bucket work later superseded by shared deterministic placement in Phase 17).

*   [x] **Index Mapping / Day Number (historical):** Earlier schedule path used short indices and `day_number` buckets for local LLM outputs; day placement now uses `app.core.scheduling` without chat completions.
*   [x] **Priority Mapping:** Implemented numerical prioritization (`URGENT=0`, `HIGH=1`) to ensure correct sorting in batch processing.
*   [x] **Skip Overdue Items:** Modified AI Scheduler to explicitly exclude already overdue items from the rescheduling pool, ensuring user-defined deadlines are respected.

---

## Phase 15: Outage Resilience & Audit Observability ✅
**Goal:** Guarantee automatic recovery from multi-day credential/network outages and surface operational failures directly in the UI.

*   [x] **7-Day Polling Window & 14-Day Deduplication:** Expanded the IMAP search window from 3 days to 7 days, backed by 14-day duplicate filtering via `AuditLog.message_id`. Ensures Nimbus automatically catches up and backfills all missed emails following multi-day token expirations or system downtime.
*   [x] **Integration Failure Auditing:** Instrument backend email polling and OAuth token exchange to record `email.token_refresh_failed`, `email.auth_failed`, `email.connection_failed`, and `auth.login_failed` directly in the `AuditLog` table with full error descriptions.
*   [x] **Intelligent Failure Throttling:** Added a 1-hour rate limit per user for integration failure audit events so background 60s polling alerts immediately without flooding the audit table.
*   [x] **Frontend Observability:** Updated the Activity / Audit Logs modal with dedicated status badges and error detail summaries for all authentication and email failure events.
*   [x] **Calendar View & Build Stability:** Fixed TypeScript type narrowing in `CalendarView` via `for...of` loops, ensuring clean production builds.
*   [x] **Comprehensive Test Coverage:** Added unit tests verifying token refresh failure logging, missing refresh token handling, and IMAP auth error auditing (110 passed backend tests).

---

## Phase 16: Transient vs. Permanent Error Classification & Performance Tuning ✅
**Goal:** Differentiate recoverable network glitches from permanent credential/data errors, guarantee automated retry semantics, and eliminate request aborts.

*   [x] **Transient vs. Permanent Error Differentiation:**
    *   Tagged all error audit events (`email.connection_failed`, `email.token_refresh_failed`, `email.task_creation_failed`) with `error_class: "transient" | "permanent"` and `is_transient: bool`.
    *   Network timeouts, socket drops, and provider 5xx HTTP gateway errors are classified as transient (`is_transient: true`).
    *   Missing refresh tokens, HTTP 400/401 OAuth rejections (`invalid_client`, `invalid_grant`), and malformed email/DB errors are classified as permanent (`is_transient: false`).
*   [x] **Automated Retry Semantics & Poison-Pill Isolation:**
    *   IMAP connection drops trigger an immediate 3-second retry before alerting.
    *   Individual email network/timeout drops abort the current batch *without* marking the message `\Seen` or recording it in `processed_ids`, guaranteeing it auto-retries on the next 60-second polling cycle.
    *   Permanent payload/parsing errors are marked `\Seen` and recorded in `AuditLog` (`email.task_creation_failed`, `is_transient: false`) to isolate poison pills and prevent infinite retry loops.
*   [x] **Frontend Visual Differentiation:**
    *   Audit Logs modal renders amber icons with `[Transient - Auto-Retrying]` for transient events, clarifying that the system will automatically self-heal.
    *   Permanent errors render in red with `[Permanent - Action Required]` (e.g. re-login via SSO).
    *   Implemented `isTransientError()` heuristic fallback for seamless backward compatibility with older database audit logs.
*   [x] **Connection Recovery Observability:**
    *   Added `email.connection_recovered` event, automatically logged with a green `MailCheck` icon and confirmation message when the background worker successfully connects and authenticates after an outage.
*   [x] **SSL Handshake Tracking & Fast Failure:**
    *   Wrapped `aioimaplib.IMAP4_SSL` to actively monitor connection tasks, instantly catching TLS/TCP handshake drops (such as `SSLError: WRONG_VERSION_NUMBER`), eliminating 60s blocking hangs and preventing unretrieved asyncio task exceptions in uvloop.
*   [x] **Scheduler & Polling Performance Optimization:**
    *   Restored `UNSEEN SINCE <7 days ago>` query for email polling, reducing scan times from >50s to <4s in large mailboxes (100k+ messages).
    *   Schedule runs no longer call a chat model for day buckets; placement is shared deterministic logic in progress batches (historically capped LLM schedule payloads before that change).

---

## Phase 17: Bounded Sprint Planning, AI Scheduler Scaling (150 Tasks) & Progress Telemetry ✅
**Goal:** Bound the sprint calendar to a readable 2-week window, scale AI scheduling up to 150 tasks, pull far-future outliers into the sprint, and provide real-time progress feedback.

*   [x] **Sprint Window Bounding:** Implemented `getSprintPlanRange` in `frontend/lib/sprint-plan.ts` to bound the sprint view to 10 weekdays from today (`SPRINT_WEEKDAYS = 10`) with a 7-day overdue lookback cap (`OVERDUE_LOOKBACK_DAYS = 7`), preventing calendar timeline sprawl (e.g. 55-day wide columns).
*   [x] **Outlier Tasks Dropdown Menu:** Added `<Button><CalendarClock /> X outside this plan</Button>` dropdown menu to display tasks older than the plan or scheduled beyond the 10-day sprint window, with one-click issue inspection.
*   [x] **AI Scheduler Scaling (150 Tasks):** Raised `MAX_SCHEDULABLE_ISSUES = 150` with 20-task progress batches and load balancing across the sprint.
*   [x] **Assignee Scoping Alignment:** Aligned `schedule_sprint` query to `assignee_id = current_user.id` (and client `owner_id`), matching the calendar view's query scope.
*   [x] **Far-Future Outlier Prioritization:** Prioritized unscheduled and far-future tasks (`due_date > sprint_end_date`) to guarantee placement into the active 10-day sprint window.
*   [x] **Real-Time Progress Endpoint & UI:** Added `GET /api/v1/ai/schedule/progress` and animated purple progress bar in frontend polling every 750ms with processed/total task counters.
*   [x] **Comprehensive Test Suites:** Added frontend unit tests (`frontend/lib/sprint-plan.test.ts` via native Node.js test runner) and backend pytest suites covering far-future rebalancing, assignee scoping, progress polling, and shared placement.
*   [x] **Email due dates (bug fix):** New email tasks are dated within the current 2-week sprint instead of landing outside the plan.
*   [x] **Email create order (bug fix):** Summary, Message-ID audit, and IMAP `\Seen` complete before embedding so a slow embed cannot leave orphan duplicates without an AI summary.
*   [x] **Shared sprint placement:** Email create and AI Schedule both use `resolve_task_due_date` / `place_on_sprint` (content deadlines, time-sensitive early placement, lightest-day load balance; no chat completion for day buckets).
*   [x] **Time-sensitive early placement:** Without a pinable deadline, urgent/high and time-sensitive content (e.g. upcoming earnings calendars, reminders, near/past event dates) prefer the first two weekdays so medium newsletter-style tasks do not land on day 10 of the sprint.
*   [x] **Task feedback learning:** Issue detail Feedback button → `task_feedback` upsert + `User.preferences` phrase rules for that task's schedule and priority ratings. Mentioned dates in the task text are pinned by the scheduler. Few-shots and priority shifts apply only when the new text matches.
*   [x] **Schedule provenance:** `ai_scheduler` and user `issue.update` audits record old/new due dates (and placement_reason for AI).
