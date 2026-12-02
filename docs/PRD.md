# Product Requirements Document (PRD): Nimbus — AI-Native Project Management

## 1. Introduction

### 1.1 Purpose
**Nimbus** is a production-grade project management platform designed to replace legacy tools like Jira/Linear. It combines a real-time Kanban board, semantic AI features, and deep email integration into a single, cohesive product.

### 1.2 Vision
An **AI-Native OS for software delivery**. Unlike legacy tools where AI is a plugin, Nimbus uses AI as the underlying engine — automating planning, triaging issues, and converting emails into tasks automatically.

### 1.3 Market Comparison
| Feature | Jira | Linear | **Nimbus** |
| :--- | :--- | :--- | :--- |
| **Primary Focus** | Enterprise config | Developer velocity | **Local AI + Email Automation** |
| **Data Entry** | Manual forms | Fast forms | **Natural Language + Email** |
| **Search** | Keyword / JQL | Fast keyword | **Semantic / Vector search** |
| **AI Integration** | Bolt-on | Minimal | **Core architecture (Local MLX / Llama 3)** |
| **Email Integration** | None | None | **SSO-linked IMAP inbox** |

---

## 2. Core Features & Functional Requirements

### 2.1 Project Management
*   **Projects:** Container for issues. Every issue belongs to exactly one project.
*   **Auto-Created Project:** On first login, Nimbus automatically creates a **"General"** project for you. This serves as your default workspace for all issues, including those generated from email.
*   **Context Switching:** Users switch between projects to filter Board/List views.

### 2.2 Issue Tracking
*   **Kanban Board:** Drag-and-drop with real-time WebSocket updates.
*   **List View:** Sortable, filterable, high-density table.
*   **My Calendar:** User-centric 2-week sprint timeline (10 weekdays from today with up to 7-day overdue lookback) showing all assigned tasks across all projects, with an outlier dropdown for tasks scheduled outside the active plan.
*   **Visual Indicators:** Overdue (red), unassigned (blue), unscheduled (amber).

### 2.3 SSO & Email Integration
*   **Single Sign-On:** Login via Google or Outlook (OAuth2 PKCE).
*   **Email Inbox:** View the last 3 days of inbox emails from within Nimbus ("View Inbox" button in the header).
*   **Manual Task Creation:** Convert one or more emails to tasks in bulk. Tasks are automatically assigned to the logged-in user and created in the "General" project, dated via the same shared sprint placement as AI Schedule (content deadlines, time-sensitive early days, otherwise lightest-day within the 2-week sprint).
*   **Intelligent Extraction:** AI identifies and extracts a structured task from a single email, creating a new issue for it.
*   **Resilient Fallback:** If AI extraction fails or returns malformed data, Nimbus automatically creates a "Raw" task from the email subject and body to ensure zero data loss.
*   **Automation Toggle:** Users can enable/disable automatic email-to-task generation in User Settings. When enabled, the background worker polls for emails since the last 7 days every minute, checking for unique Message-IDs in database audit logs from the last 14 days to process new emails regardless of their read status and seamlessly catch up after multi-day outages. Credential failures (`email.token_refresh_failed`), authentication errors, and connection drops are recorded in the audit log table (throttled to 1/hour per user) for immediate operational visibility.

### 2.4 AI-Native Core (Local MLX + Llama 3)
*   **AI Project Planner:** Converts unstructured text into structured tasks with auto-scheduled due dates.
*   **AI Scheduler:** Redistributes open (non-done, non-canceled) tasks across the next 10 business days using the same placement engine as new-email tasks (content deadlines, time-sensitive early placement, lightest-day load balance, topic-specific Feedback). **Overdue tasks (due before today) are skipped.** Processes in batches of **20**, scalable to 150. The calendar focuses on the active 2-week sprint window with an outlier indicator.
*   **Task Feedback:** Issue detail **Schedule & priority feedback** control under Due Date (independent of Complete / AI Summary) lets users rate schedule/priority quality. Each rating applies only to later tasks that share a phrase with that one. Dates in the email are scheduled by the placement engine, not by a holiday list.
*   **Smart Search:** Semantic search using `pgvector` cosine distance.
*   **Auto-Triage:** Suggests issue priority using Llama 3.2 via MLX.
*   **Similar Issues:** Detects likely duplicates during issue creation.
*   **Issue Summaries:** Generates per-issue AI summaries with next steps.
*   **AI Filters:** Natural language to structured issue filters.
*   **Client Updates:** Drafts weekly client-facing status updates per project.
*   **Dependency Detection:** Identifies and persists issue dependencies.

### 2.5 User Roles & Access
*   **Roles:** Admin, Member, Client.
*   **Client Portal:** Restricted view showing only relevant client issues.
*   **Audit Logs:** Track mutations (create/update/delete) with user attribution. Capture entity titles and specific field-level changes for full accountability, including AI-driven scheduling events. ([Learn more](AUDITS.md))

### 2.6 File Storage
*   **Attachments:** MinIO (S3-compatible) for secure file uploads.

---

## 3. Technical Architecture
*   **Frontend:** Next.js 15 (Stable), Tailwind CSS, Shadcn/UI, React Query.
*   **Backend:** FastAPI (Python), SQLAlchemy (Async), Alembic.
*   **Database:** PostgreSQL 16 with `pgvector`.
*   **Infrastructure:** Docker Compose, Redis, MinIO.
*   **AI Engine:** Local MLX (`mlx-lm` + Llama 3.2 & 3.1 for inference, `sentence-transformers` + nomic-embed-text-v1 for embeddings).
*   **Email:** IMAP/XOAUTH2 via `aioimaplib` using SSO tokens.

---

## 4. Non-Functional Requirements
*   **Performance:** Dashboard load < 1.5s; real-time sync < 200ms.
*   **Privacy:** All AI processing runs locally on the host machine via MLX. No data leaves the user's environment.
*   **Reliability:** OAuth tokens are automatically refreshed. Email polling is atomic (using `BODY.PEEK`) and idempotent; a new polling job is only enqueued if one isn't already pending in the queue. The background worker includes a built-in reconnection strategy for Redis/DB failures to ensure continuous operation.
