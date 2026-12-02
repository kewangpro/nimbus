# UX/UI Design Specification: Nimbus

## 1. Design Philosophy
*   **"Speed is a Feature":** All interactions use optimistic UI updates — the UI responds immediately, the server catches up.
*   **AI-Augmented, Not AI-Gated:** AI features are "magic shortcuts" (✨ / 🪄 labels), never required steps.
*   **Clean & Focused:** Minimalist aesthetic that reduces visual clutter and surfaces what matters.
*   **SSO-Native:** The user's identity is their email account. No separate email settings needed.

---

## 2. Visual Style Guide
*   **Backgrounds:** `#0F1115` (Dark), `#FFFFFF` (Light).
*   **AI Accent:** Purple shades (`#A371F7`) for all AI-powered actions.
*   **Status Colors:**
    *   **Todo:** Blue (`bg-blue-50`)
    *   **In Progress:** Yellow (`bg-yellow-50`)
    *   **Done:** Green (`bg-green-50`)
    *   **Canceled:** Grey (`bg-gray-100`)

---

## 3. Key Interfaces

### 3.1 Dashboard Layout
*   **Sidebar (left):** Primary navigation.
    *   **My Calendar** — Global, user-centric sprint timeline.
    *   **Inbox** — Under My Calendar.
    *   **Projects** — List of all projects. Clicking opens the project workspace.
    *   **User Profile / Settings** — Logout and preferences (including email automation toggle).
*   **Main Content Area:** Dynamic based on sidebar selection.
*   **Header:** Smart Search, AI Plan, Activity / Audit Logs, user menu.

```
+------------------------------------------------------------------+
|  [Smart Search...]          [AI Plan]  [Activity]  [User]        |
+----------+-------------------------------------------------------+
| SIDEBAR  |  MAIN CONTENT                                         |
|          |                                                       |
| Calendar |  (Calendar | Board | List | Inbox)                    |
| Inbox    |                                                       |
| Projects |                                                       |
|  - Gen.  |                                                       |
|  - ...   |                                                       |
| Settings |                                                       |
+----------+-------------------------------------------------------+
```

### 3.2 View Contexts

**My Calendar (Global)**
*   Responsive horizontal-scroll sprint timeline for the active 2-week sprint window (10 weekdays from today with up to 7-day overdue lookback).
*   Shows all tasks assigned to the current user across **all projects**.
*   Outlier indicator: Dropdown menu displaying tasks scheduled outside this plan window ("Older than this plan" and "Beyond this sprint") with one-click issue detail inspection.
*   Visual indicators: project context on each card, overdue highlights.

```
+------------------------------------------------------------------+
| My Calendar          [Show Weekends] [Show Completed]            |
|                      [N outside this plan v]  [AI Schedule]      |
|                      [======== progress bar (while running) ===] |
+--------+--------+--------+--------+--------+--------+------------+
| Mon 10 | Tue 11 | Wed 12 | Thu 13 | Fri 14 | Mon 17 |  ...  -> |
| +----+ | +----+ |        | +----+ |        | +----+ |            |
| |Task| | |Task| |        | |Task| |        | |Task| |            |
| +----+ | +----+ |        | +----+ |        | +----+ |            |
+--------+--------+--------+--------+--------+--------+------------+
```

**Project Workspace**
*   **Board:** Kanban for workflow management.
*   **List:** High-density sortable table.

```
Board:
+-------------+  +-------------+  +-------------+  +-------------+
| Todo        |  | In Progress |  | Done        |  | Canceled    |
| +---------+ |  | +---------+ |  |             |  |             |
| | card    | |  | | card    | |  |             |  |             |
| +---------+ |  | +---------+ |  |             |  |             |
+-------------+  +-------------+  +-------------+  +-------------+

List:
+------+----------+--------+----------+----------+
| Pri  | Title    | Status | Due      | Assignee |
+------+----------+--------+----------+----------+
|  *   | Task A   | Todo   | Nov 12   | Ke       |
+------+----------+--------+----------+----------+
```

### 3.3 My Inbox View

*   **Trigger:** "Inbox" button located in the **sidebar under "My Calendar"**.
*   **Layout:** Primary view in the main pane (similar to My Calendar).
*   **Content:** 
    *   Responsive grid of recent emails (subject, from, date, snippet).
    *   "Task" button on each email card.
*   **Action:** Clicking "Task" uses AI to extract task details and creates it in the **"General"** project.
*   **Refresh button** (↻) to re-fetch latest emails.
*   Empty state: "No recent emails found. Your inbox is clear or SSO isn't fully linked."

```
+------------------------------------------------------------------+
| Inbox                                              [Refresh]     |
+---------------------------+---------------------------+----------+
| Subject / From / Date     | Subject / From / Date     |          |
| Snippet...                | Snippet...                |   ...    |
|              [+ Task]     |              [+ Task]     |          |
+---------------------------+---------------------------+----------+
```

### 3.4 User Settings
*   **Email Automation:** Checkbox to enable/disable automatic background email polling.
    *   When **enabled**: Background worker polls every minute for UNSEEN emails from the last **7 days** and creates tasks automatically.
    *   When **disabled**: No automatic polling; manual inbox access is still available.

### 3.5 Issue Detail Modal (task card)

Primary surface for editing a task, AI Summary, dependencies, and **Schedule & priority feedback**. Feedback sits under Due Date — not beside Generate Summary, and not after Complete.

```
+----------------------------------------------------------+
| Title                                         [Overdue?] |
| id • Created MMM d, yyyy                                 |
+----------------------------------------------------------+
| (if overdue)  Due on MMM d   [Do Today]  [Complete]     |
+----------------------------------------------------------+
| Project              | Assign To                         |
| Status               | Priority                          |
| Due Date             |  (click to edit)                  |
|                                                          |
| Schedule & priority feedback          [Feedback]         |
| +------------------------------------------------------+ |
| | Was this prioritized and scheduled well?             | |
| | Schedule: [Looks good] [Too late] [Too early]        | |
| | Priority: [Looks good] [Too high] [Too low]          | |
| | Add a comment...                    [Cancel][Submit] | |
| +------------------------------------------------------+ |
|                                                          |
| AI Summary                         [Generate Summary]    |
| +------------------------------------------------------+ |
| | summary text / next steps                            | |
| +------------------------------------------------------+ |
| Description                                              |
| Dependencies                     [Detect Dependencies]   |
+----------------------------------------------------------+
| [Delete]                                    [Close/Save] |
+----------------------------------------------------------+
```

### 3.6 AI Feature Access Points

#### 🤖 AI Planner
*   **Location:** Global header "AI Plan" button.
*   **Interaction:** Text area for free-form project brain dumps.
*   **Output:** Structured tasks with auto-scheduled due dates (Mon-Fri), auto-assigned to the current user.

#### 📅 AI Schedule
*   **Location:** Calendar view "AI Schedule" button.
*   **Interaction:** One click to redistribute open/unscheduled tasks across the next 10 business days using the same placement rules as new-email tasks — a date the task mentions as a bound is pinned, urgent/high and time-sensitive content prefer early days, and Feedback applies only to tasks that share a phrase with the rated one. Everything else uses lightest-day balance (scalable up to 150). Displays real-time progress bar with live task counters (polling `/ai/schedule/progress`) and live 4-second calendar polling. **Overdue tasks are skipped** to respect their original deadlines.

#### 🔎 Smart Search
*   **Location:** Global header "Smart Search..." input.
*   **Interaction:** Semantic search across all issues using vector embeddings.

#### 🪄 Other AI Tools (in Issue Detail / Create dialogs)
*   **Schedule & priority feedback:** Control under **Due Date** on the issue detail modal (not tied to Complete or AI Summary). Rates whether schedule/priority feel right (`Looks good` / too late|early / too high|low). The rating applies only to later tasks that share a phrase with this one. A date written in the email is what pins the due date.
*   **Auto-Triage:** Suggests priority on new issues (prompt may include user Feedback few-shots).
*   **Similar Issues:** Detects likely duplicates during creation.
*   **AI Summary:** Generates per-issue summary + next steps.
*   **AI Filters:** Natural language filters in List View.
*   **Client Update:** Drafts weekly status summaries per project.
*   **Detect Dependencies:** Identifies blocking relationships between issues.

---

## 4. Visual Indicators
Consistent across Board, List, and Calendar:
*   **🔴 Overdue:** Red border/background — high urgency, past due date.
*   **🟠 Unscheduled:** Amber border/background — active task with no due date.
*   **🔵 Unassigned:** Blue border/background — active task with no owner.
*   **Priority Pips:** Color-coded dots (Red=Urgent, Orange=High, Blue=Medium, Grey=Low).

---

## 5. Key User Flows

### 5.1 "Email to Task" (Manual)
1. User clicks **"View Inbox"** in the sidebar (under My Calendar).
2. Modal loads the last 3 days of inbox emails via SSO.
3. User reviews an email, clicks **"+ Task"**.
4. AI extracts task details; task is created in the **General** project, assigned to the user.

### 5.2 "Email to Task" (Automatic)
1. User enables **"Email Automation"** in User Settings.
2. System polls the inbox every minute for emails from the last **7 days**, filtering out already processed ones using unique Message-IDs.
3. AI processes each email → creates a task in the **General** project, assigned to the user.

### 5.5 Rate Schedule / Priority (Feedback)
1. User opens an issue (Board / List / Calendar).
2. In Issue Detail, under **Due Date**, clicks **Feedback**.
3. Chooses schedule and/or priority ratings (optional comment) → **Submit**.
4. Modal stays open; toast confirms; preferences update for future AI Schedule / email / triage.


### 5.3 "Plan to Execution"
1. User opens **AI Planner** → types a free-form project plan.
2. AI generates structured issues with balanced due dates.
3. User confirms → switches to **Calendar** → clicks **AI Schedule** for final optimization.
4. User opens the **Board** to begin drag-and-drop workflow management.

### 5.4 Sprint Management
1. User views **My Calendar**.
2. Toggles "Show Completed" for progress review.
3. Drags a task to reschedule. Preference is auto-saved.
