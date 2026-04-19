# Prompt Manager — Complete User Manual

> **Version:** Phase 10 (MCP Integration complete)  
> **Web UI:** http://localhost:8000  
> **MCP Transport:** stdio (Claude Desktop)

---

## Table of Contents

- [Part 1 — What Is Prompt Manager?](#part-1--what-is-prompt-manager)
  - [The Problem](#the-problem)
  - [The Solution](#the-solution)
  - [Core Concepts](#core-concepts)
  - [Two Interfaces](#two-interfaces)
- [Part 2 — Feature Overview](#part-2--feature-overview)
- [Part 3 — How to Use Each Feature](#part-3--how-to-use-each-feature)
  - [3.1 Getting Started](#31-getting-started)
  - [3.2 Creating a Project](#32-creating-a-project)
  - [3.3 Adding and Managing Phases](#33-adding-and-managing-phases)
  - [3.4 Prompt Editor](#34-prompt-editor)
  - [3.5 Version Control](#35-version-control)
  - [3.6 AI Review Pipeline](#36-ai-review-pipeline)
  - [3.7 Token Estimation and Budget Tracking](#37-token-estimation-and-budget-tracking)
  - [3.8 Story Mode](#38-story-mode)
  - [3.9 Handoff Generator and Agent Sessions](#39-handoff-generator-and-agent-sessions)
  - [3.10 MCP Server — Claude Desktop Integration](#310-mcp-server--claude-desktop-integration)
  - [3.11 Auto-Generation Tools](#311-auto-generation-tools)
- [Part 4 — Master SOP: Complete Project Workflow](#part-4--master-sop-complete-project-workflow)
- [Appendix A — Keyboard Shortcuts](#appendix-a--keyboard-shortcuts)
- [Appendix B — All 44 MCP Tools Reference](#appendix-b--all-44-mcp-tools-reference)
- [Appendix C — Prompt Template Structure](#appendix-c--prompt-template-structure)

---

# Part 1 — What Is Prompt Manager?

## The Problem

When building software with AI coding agents (Claude Code, Claude Desktop, Cursor, etc.), developers run into the same set of frustrating problems:

**1. Context loss between sessions**  
Every new chat session starts from zero. You paste the same project description again and again. The agent asks the same clarifying questions. You lose 10–20 minutes just getting the agent back up to speed.

**2. Prompts written ad-hoc, never improved**  
You type a rough prompt in the chat, get mediocre output, and rewrite it in the next session — with no record of what worked or what didn't. There is no version history, no diff, no way to roll back.

**3. No structure across a large project**  
A real app has 10–20 development phases. Each phase depends on earlier ones. Without a system, prompts sprawl across text files, Notion pages, or just your memory. You can't track which phases are done, which are in progress, which are blocked.

**4. Token budgets invisible**  
You paste a long prompt and the agent truncates it silently. Or you use an expensive model (Opus) when a cheaper one (Haiku) would have worked. There is no dashboard showing you what you are spending or where the heavy prompts are.

**5. AI output drifts from project decisions**  
Phase 5's agent doesn't know about the architectural decision made in Phase 2. The color scheme defined in Phase 1 is forgotten by Phase 8. Every new agent starts uninformed.

**6. No handoff mechanism**  
When you hit the context limit mid-project, you have no clean way to transfer state to the next agent. You write a summary by hand — imprecise, incomplete, inconsistent.

---

## The Solution

Prompt Manager is a **local-first prompt version-control system** that treats every development phase of your app as a versioned document — like Git for your AI prompts.

It gives you:

| Problem | How Prompt Manager Solves It |
|---|---|
| Context loss | Resumable prompts and transition documents capture full session state |
| Ad-hoc prompts | Structured templates + AI review pipeline (Enhance / Optimize / Detail UI) |
| No project structure | Projects → Phases with status, dependencies, and ordering |
| Token budgets invisible | Real-time token counter, model comparison, budget alerts, Token Dashboard |
| AI output drifts | Context injection pulls completed phase summaries into new phase prompts |
| No handoff mechanism | Handoff Generator creates a transition doc + a self-contained resumable prompt in one click |

---

## Core Concepts

Understanding these five concepts unlocks everything else.

### Project
A project represents one software application. It contains a name, description, technology stack, a design system (colors), and a collection of phases. Everything lives inside a project.

**Example:** `Saithanyam Fitness App` — Kotlin, Jetpack Compose, Room DB, Firebase

### Phase
A phase is one development stage within a project — a discrete unit of work that produces specific code. Phases are ordered, can depend on each other, and move through three statuses:

- 🔒 **Locked** — Dependencies not yet complete; cannot be edited
- 🔄 **In Progress** — Currently being worked on
- ✅ **Completed** — Done; dependent phases are unlocked

**Examples:** `phase_01: Base Architecture`, `phase_02: Authentication`, `phase_03: Home Screen`

### Prompt
A structured Markdown document inside each phase — the actual instructions you give to an AI coding agent. A well-formed prompt has six sections:

```
## Context          ← project background, what came before
## UI Details       ← colors (#HEX), typography, icons
## Features         ← numbered list of what to build
## Logic            ← how it works (state management, data flow)
## Constraints      ← rules the agent must follow
## Expected Output  ← files to produce, completion marker
```

### Commit
A saved snapshot of a prompt at a point in time — identical to a Git commit. Every commit has a hash, a message, a timestamp, and a token count. You can compare any two commits (diff), restore any old version (rollback), and label important commits (tags).

### Branch
A named line of prompt development — identical to a Git branch. Use branches to experiment with alternative prompt strategies without affecting your main (stable) version. Branches can be merged with conflict resolution.

---

## Two Interfaces

Prompt Manager has two ways to interact with it:

### Web UI (http://localhost:8000)
A browser-based interface for visually writing, reviewing, and managing prompts. Best for:
- Writing and editing prompts
- Viewing version history and diffs
- Resolving branch merge conflicts
- Reviewing the Token Dashboard
- Managing handoffs and sessions

### MCP Server (Claude Desktop)
Prompt Manager registers itself as a Model Context Protocol server. Inside Claude Desktop you can have a **natural language conversation** to create projects, generate prompts, run reviews, and generate handoffs — without opening a browser. Best for:
- Creating a project from an app idea in one message
- Auto-generating all phase prompts
- Asking Claude to review and improve prompts
- Getting a resumable prompt before hitting the context limit

---

# Part 2 — Feature Overview

| # | Feature | What It Does | Interface |
|---|---|---|---|
| 1 | **Projects & Phases** | Create and organise multi-phase app projects with status tracking and dependencies | Web UI + MCP |
| 2 | **Prompt Editor** | Write structured Markdown prompts with live preview, section navigator, color swatches, and version info bar | Web UI |
| 3 | **Version Control** | Git-like commits, branches, tags, diffs, and rollback for every phase prompt | Web UI + MCP |
| 4 | **AI Review Pipeline** | Enhance (add edge cases), Optimize (cut tokens), Detail UI (expand design specs) using Claude API | Web UI + MCP |
| 5 | **Token Estimation** | Real-time token count with context+dependency breakdown, model comparison, budget alerts, cost in USD and INR | Web UI + MCP |
| 6 | **Story Mode** | Generate plain-English explanations of technical prompts for stakeholders and design reviews | Web UI + MCP |
| 7 | **Handoff Generator** | Create transition documents and self-contained resumable prompts for seamless agent-to-agent handoffs | Web UI + MCP |
| 8 | **Agent Sessions** | Track which phases an agent worked on and link sessions to handoffs | Web UI + MCP |
| 9 | **MCP Server** | 44 tools exposing all features to Claude Desktop via natural language conversation | MCP only |
| 10 | **Auto-Generation** | AI-powered phase planning and prompt generation — create an entire project from a one-paragraph idea | MCP only |

---

# Part 3 — How to Use Each Feature

---

## 3.1 Getting Started

### Prerequisites

- Python 3.11 or later installed
- `uv` package manager (recommended) or `pip`
- A modern web browser (Chrome, Edge, Firefox, Safari)
- *(Optional)* Claude Desktop for MCP integration
- *(Optional)* An Anthropic API key for AI Review and Story Mode features

### Starting the Server

Open a terminal in the project directory and run:

```bash
# Using uv (recommended)
uv run uvicorn server.main:app --reload

# Or using the venv directly
.venv/Scripts/python.exe -m uvicorn server.main:app --reload
```

The server starts at `http://localhost:8000`. Keep this terminal open while using the app. The `--reload` flag auto-restarts when code changes.

### Opening the Web UI

1. Start the server (above)
2. Open your browser and navigate to `http://localhost:8000`
3. You land on the **Dashboard** — your list of projects

### Setting Up Claude Desktop (MCP)

1. Locate or create the Claude Desktop config file at:
   - **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`
   - **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`

2. Open the `claude_desktop_config.json` file at the project root — it contains a pre-filled example:

```json
{
  "mcpServers": {
    "prompt-manager": {
      "command": "C:\\Users\\PrasanthSubramanian\\Codes\\projects\\prompt_manager\\.venv\\Scripts\\python.exe",
      "args": [
        "C:\\Users\\PrasanthSubramanian\\Codes\\projects\\prompt_manager\\server\\mcp\\server.py"
      ],
      "env": {
        "ANTHROPIC_API_KEY": "your-api-key-here"
      }
    }
  }
}
```

3. Copy this config to the Claude Desktop config file location
4. Replace `your-api-key-here` with your actual Anthropic API key (optional — only needed for review/story features through MCP)
5. Restart Claude Desktop completely
6. Look for the 🔧 tools icon in the Claude Desktop chat interface — this confirms MCP is connected

> 💡 **Verify connection:** Type `List all my Prompt Manager projects` in Claude Desktop. Claude should call the `list_projects` tool and return your project list (or indicate no projects exist yet).

---

## 3.2 Creating a Project

### Web UI — Step by Step

1. Open `http://localhost:8000` — you are on the Dashboard
2. Click **+ New Project** (top-right button)
3. Fill in the modal form:
   - **Project Name** *(required)* — the name of your app, e.g. `Saithanyam Fitness App`
   - **Description** — one or two sentences describing what the app does
   - **Tech Stack** — comma-separated list, e.g. `Kotlin, Jetpack Compose, Room DB, Firebase`
4. Click **Create Project**
5. You are taken to the **Project Detail** page

### MCP (Claude Desktop) — One-Liner

```
Create a project called "Habit Tracker" for an Android app that tracks daily habits 
with streaks and progress charts. Tech stack: Kotlin, Jetpack Compose, Room DB.
```

Claude calls `create_project` and returns the project slug for future reference.

> 📋 **SOP — Project Creation Best Practices**
>
> - **Name:** Use the final app name, not "My App" or "Project 1". You cannot rename a project without losing its slug.
> - **Description:** Include the platform (Android, iOS, Web), the primary user action, and the key differentiator. Example: *"Android fitness app where users log workouts, track personal records, and view progress charts."*
> - **Tech Stack:** Be specific. `Kotlin, Jetpack Compose, Room DB, Hilt, Retrofit` is better than `Kotlin`. The AI review pipeline uses the tech stack to generate accurate code constraints.
> - **Design System:** You can add colors later via `update_project` (MCP) or by setting them in the prompt's `## UI Details` section — the editor extracts them automatically.

---

## 3.3 Adding and Managing Phases

### Web UI — Adding a Phase

1. Open a project (Dashboard → click a project card)
2. On the Project Detail page, click **+ Add Phase** (bottom of the phase timeline)
3. Fill in the modal:
   - **Phase Name** *(required)* — e.g. `Home Screen`, `Authentication`, `Data Layer`
   - **Description** — what this phase builds; one sentence is enough
   - **Dependencies** — comma-separated phase IDs that must be completed first, e.g. `phase_01,phase_02`. Leave blank if no dependencies.
4. Click **Add Phase**
5. The new phase appears at the bottom of the timeline with status 🔒 **Locked** (if it has unmet dependencies) or 🔄 **In Progress** (if it has none)

### Changing Phase Status

On the Project Detail page each phase card shows the current status. Status changes happen automatically when:
- You mark dependencies as completed → locked phase becomes in_progress
- You click **Mark Complete** inside the editor → phase becomes completed

To manually change status in the editor:
1. Open the phase in the editor
2. The status badge is shown in the top bar (e.g., `in progress`)
3. If the phase is completed, a green banner shows "Phase marked as completed — editing will reopen it"
4. Click **Reopen for editing** to set it back to in_progress

### Phase Templates

When you open an editor for an empty phase, a **template selector** appears in the top bar (labeled `Choose template…`). Selecting a template fills the editor with a structured starting point:

| Template | Best For |
|---|---|
| **Screen** | Any UI screen (home, profile, settings, detail) |
| **Feature** | Business logic, auth, notifications, payments |
| **Architecture** | Base setup, project structure, DI, navigation |
| **API** | Backend integration, Retrofit, network layer |
| **Custom** | Blank — start from scratch |

> 📋 **SOP — Phase Design Best Practices**
>
> - **Naming:** Use noun + type: `Home Screen`, `Auth Feature`, `Data Layer`, `Settings Screen`. Avoid vague names like `Phase 3` or `More Features`.
> - **Size:** Each phase should produce 2–5 files of code. If a phase produces more than 10 files, split it.
> - **Dependencies:** Set dependencies accurately — they control which phases unlock and which previous-phase summaries get injected into context. A common dependency chain: `Base Architecture → Data Layer → Home Screen → Detail Screen`.
> - **One template per phase:** Choose the template that closest matches the phase type. You can always customize after applying.

---

## 3.4 Prompt Editor

The Editor is the central feature of Prompt Manager. Open it by clicking **Edit Prompt** on any phase card.

### Layout Overview

The editor has three main areas:

```
┌─────────────────────────────────────────────────────────────────┐
│  Top Bar  [Project Name / phase_id: Phase Name] [status badge]  │
│           [Context] [Save ▾] [🔄 Handoff] [✦ Review ▾]         │
├─────────────────────────────────────────────────────────────────┤
│  Version Bar  [Branch: main ▾] [HEAD: a1b2c3] [● 2 uncommitted] │
├───────────────┬─────────────────────────┬───────────────────────┤
│               │                         │  Preview              │
│  Section      │                         │  Colors               │
│  Navigator    │    Editor (textarea)    │  History              │
│               │                         │  Tokens               │
│  (drag to     │                         │  Review               │
│   reorder)    │                         │                       │
├───────────────┴─────────────────────────┴───────────────────────┤
│  Status Bar: 245 words · 6 sections · Saved 2 min ago · ●       │
│              Ctrl+S save · Ctrl+Shift+S commit · Ctrl+B bold    │
└─────────────────────────────────────────────────────────────────┘
```

### Top Bar Buttons

| Button | Action |
|---|---|
| `← Project Name` | Return to Project Detail page |
| Status badge | Shows current phase status (locked / in progress / completed) |
| `Choose template…` | Apply a starting template (visible only when prompt is empty) |
| `Prompt` / `Story` toggle | Switch between the prompt editor and the Story viewer |
| `⬡ Context` | Inject project context into the `## Context` section |
| `Save` | Save without creating a version commit |
| `Save ▾ → Save only` | Same as Save |
| `Save ▾ → Save & Commit` | Save and open the commit message dialog |
| `🔄 Handoff` | Open the quick handoff modal |
| `✦ Review ▾ → 🔧 Enhance` | Start an Enhance review (adds edge cases) |
| `✦ Review ▾ → ⚡ Optimize` | Start an Optimize review (reduces tokens) |
| `✦ Review ▾ → 🎨 Detail UI` | Start a Detail UI review (expands design specs) |
| `✦ Review ▾ → 📋 Review History` | Jump to the Review tab in the right panel |

### Version Info Bar

Below the top bar (visible when phase is not locked):

- **Branch:** dropdown showing the current branch. Click to switch branches or create a new one inline.
- **HEAD hash:** short hash of the last commit. Click to open the full History page.
- **Commit count** for the current branch
- **Status indicator:** `●` means uncommitted changes; `✓` means everything is saved and committed
- **Merge banner:** if a merge is in progress, shows "Merge in progress" with Resume and Abort buttons

### Section Navigator (Left Panel)

Shows all `## Heading` sections in your prompt as a vertical list. Click any section to jump to it in the editor. Drag the `⠿` handle to reorder sections — the editor content updates automatically.

### Editor (Center Panel)

A plain textarea where you write Markdown. Key behaviors:
- Spellcheck is disabled (technical content)
- The editor becomes read-only when the phase is 🔒 Locked
- `Tab` key inserts two spaces for indentation
- `Ctrl+B` wraps selected text in `**bold**`
- Markdown is not syntax-highlighted in the editor — use the Preview tab to check rendering

### Right Panel Tabs

#### Preview Tab
Live Markdown rendering of your prompt. Updates as you type (debounced). Renders: headings, bold, italic, code blocks, tables, ordered and unordered lists, HTML comments (styled distinctly as grey annotations).

#### Colors Tab
Automatically extracts hex color codes from your `## UI Details` section and displays them as swatches. The pattern it detects:
```markdown
## UI Details
- Primary: #6200EE
- Background: #121212 (dark surface)
- Accent: #03DAC6
```
Any line matching `- Label: #HEX` shows as a color swatch with the label. Up to 20 colors shown.

#### History Tab (Quick)
Shows the last 10 commits on the current branch. Each row shows the commit hash, message, token count, and date. Click **View all** to open the full History page.

Right-click a commit to access: **View Diff**, **Rollback to this version**, **Create Tag**.

#### Tokens Tab
Real-time token counting for the current prompt content (updates as you type, debounced 500ms).

- **Model selector** — choose Claude Sonnet 4.6, Opus 4.6, or Haiku 4.5
- **Progress bar** — fills proportionally to the model's input limit; turns yellow at 60%, red at 80%
- **Breakdown:**
  - Prompt only: X tokens
  - \+ Context: X tokens (project description, tech stack)
  - \+ Dependencies: X tokens (completed upstream phase prompts)
  - **Total to agent:** X tokens (bold — the actual number sent)
- **Cost display** in USD and INR
- **Section Breakdown** button — expands a table showing token % per section
- **Compare Models** button — opens a modal comparing all three models
- **Dashboard ↗** — link to the full Token Dashboard page

#### Review Tab
Shows the history of AI reviews run on this phase. Each row shows: action icon, action name (Enhance/Optimize/Detail UI), time, cost in INR, and status (accepted/rejected/pending). The total cost is shown at the bottom. Click **+ Start New Review** to open the review configuration modal.

### Status Bar (Bottom)

Shows: word count · section count · last saved timestamp · phase status · unsaved changes indicator (●)

And a reminder: `Ctrl+S save · Ctrl+Shift+S commit · Ctrl+B bold · Tab indent`

### Writing a Great Prompt

The standard six-section structure:

```markdown
# Phase Name

## Context
<!-- One paragraph: what the project is, what has been built so far,
     what this phase's job is within the larger app -->
Project: [App Name] — [one-line description]
Tech Stack: [full list]
Phase: phase_XX — [what this phase is responsible for]

Previous phases completed:
- phase_01: Base Architecture — project structure, DI, navigation ready
- phase_02: Data Layer — Room database with User, Workout entities

## UI Details
- Primary: #6200EE
- Background: #121212
- Surface: #1E1E1E
- On Primary: #FFFFFF
- Accent: #03DAC6
- Typography: Title 24sp Bold, Body 16sp, Caption 12sp
- Icons: home_filled (#FFFFFF), settings_outlined (#CCCCCC)

## Features
1. [First feature — be specific about behaviour]
2. [Second feature]
3. [Third feature]

## Logic
- [Data flow: where data comes from, how it's processed]
- [State management: what state the ViewModel holds]
- [Business rules: conditions, validations, edge cases]

## Constraints
- All strings in strings.xml, no hardcoded text
- All colors through theme attributes
- Support both light and dark theme
- Minimum touch target: 48dp
- Agent confirmation: "phase_03 code complete"

## Expected Output
- HomeScreen.kt (Compose UI)
- HomeViewModel.kt
- WorkoutRepository.kt (if new data needed)
```

> 📋 **SOP — Prompt Writing Best Practices**
>
> 1. **Always include a completion marker in Expected Output.** The line `Agent confirmation: "phase_03 code complete"` tells the agent exactly what to say when done, making it easy to detect completion.
> 2. **Use hex codes for all colors, never names.** `#6200EE` is unambiguous; `purple` is not.
> 3. **List features numerically.** Ordered lists force you to prioritise and make the agent less likely to skip items.
> 4. **Keep each feature to one sentence.** Vague features produce vague code. `Show a RecyclerView of workouts sorted by date` beats `Show workouts`.
> 5. **Use the Context section for cross-phase continuity.** List every completed phase and what it produced. This prevents the agent from re-implementing things that already exist.
> 6. **Use Context Injection (`⬡ Context`)** to auto-populate the Context section rather than writing it by hand. It pulls in completed phase summaries automatically.
> 7. **Write Constraints to prevent common mistakes:** no hardcoded strings, no business logic in the UI layer, always handle null, etc.

### Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+S` | Save (no commit) |
| `Ctrl+Shift+S` | Save & Commit (opens commit message dialog) |
| `Ctrl+Shift+I` | Inject project context into `## Context` |
| `Ctrl+B` | Bold — wraps selected text in `**...**` |
| `Tab` | Indent (two spaces) |

---

## 3.5 Version Control

Prompt Manager has Git-like version control for every phase prompt. All version history is stored in `.history/objects/` inside each phase folder.

### Creating a Commit

**Method 1 — Keyboard shortcut:** `Ctrl+Shift+S` while in the editor  
**Method 2 — Button:** Click `Save ▾` → `Save & Commit`  
**Method 3 — MCP:** `commit_prompt(project_slug, phase_id, message="...")` 

When the commit dialog opens:
1. A commit message is pre-filled automatically based on what changed (e.g., `"Added Constraints, Modified Logic"`)
2. You can keep the auto-message or type your own
3. Click **Create Commit**

The version bar shows the new HEAD hash.

> 💡 **Tip:** The very first save of a phase always auto-creates a commit even without `Save & Commit`. Subsequent saves only commit when you explicitly request it.

### Viewing History

**Quick view:** Click the **History** tab in the right panel of the editor — shows last 10 commits  
**Full view:** Click the HEAD hash in the version bar, or navigate to `/project/{slug}/phase/{phase_id}/history`

The History page shows:
- A **List View** of all commits with hash, message, token count, date, tags, and branch label
- A **Graph View** — a branching diagram showing parallel development lines
- A **Branch selector** dropdown with ahead/behind indicators for each branch

### Reading a Diff

From the History page or by right-clicking a commit → **View Diff**:

```
# Diff: a1b2c3 → d4e5f6

+7 additions  -3 deletions  ~2 modifications  token delta: +120

+ Added line (green)
- Removed line (red)
~ Modified old text (red then green)
  Unchanged context lines (grey)
```

Stats at the top: additions count, deletions count, modifications count, and the net token change.

### Rolling Back

Rolling back restores a prompt to a previous version — but it does NOT erase history. It creates a **new forward commit** recording that a rollback occurred.

**From the editor:**
1. Open the **History** tab
2. Right-click any commit → **Rollback to this version**
3. Confirm the rollback
4. The editor reloads with the old content
5. A new commit is created: `"Rolled back to a1b2c3"`

**Via MCP:**
```
rollback_prompt("my-project", "phase_03", "a1b2c3")
```

### Creating and Switching Branches

**Create a branch (Editor):**
1. Click the branch name in the **Version Bar** (e.g., `main`)
2. The branch dropdown opens showing all existing branches
3. Type a new branch name in the inline input field and press Enter
4. The branch is created from the current HEAD

**Switch branch (Editor):**
1. Click the branch name in the **Version Bar**
2. Click any other branch in the dropdown
3. The editor reloads with that branch's current content

**Via MCP:**
```
create_branch("my-project", "experiment-material3", phase_id="phase_03")
switch_branch("my-project", "experiment-material3", phase_id="phase_03")
```

### Creating Tags

Tags are permanent labels on specific commits. Use them to mark stable, tested versions.

**From History page:**
1. Right-click any commit → **Create Tag**
2. Enter a tag name (e.g., `v1.0-stable`, `tested-working`, `before-redesign`)
3. Optional: add a description

**Via MCP:**
```
create_tag("my-project", "a1b2c3", "v1.0-stable", "Tested and approved by design")
```

### Merging Branches

When you have two branches with divergent changes:

1. Navigate to `/project/{slug}/phase/{phase_id}/history`
2. Select the **source branch** (the one you want to merge FROM) and the **target branch** (the one you want to merge INTO)
3. Click **Merge** — a preview is shown
4. If there are no conflicts → **Clean Merge** — click Complete Merge
5. If there are conflicts → the Merge page opens with a three-pane view:
   - **Left:** Source version (what the branch has)
   - **Right:** Target version (what main has)
   - **Resolution:** Your custom merged result (editable)
6. For each conflict: choose Left, choose Right, or manually edit the Result panel
7. Once all conflicts are resolved, click **Complete Merge**

> 📋 **SOP — Version Control Best Practices**
>
> - **Commit frequency:** Commit after each meaningful edit — after adding a new section, after a major rewrite, before running a review. Not after every keystroke.
> - **Commit messages:** Use imperative mood: `Add error handling to Features`, `Optimize Constraints section`, `Roll back to pre-optimize state`. Auto-generated messages are fine for routine saves.
> - **Branching strategy:** Keep `main` as your stable, approved prompt. Create branches for: (1) experimental rewrites, (2) different UI styles, (3) variations requested by stakeholders.
> - **Tags strategy:** Tag every version you hand to an AI coding agent. Use `v1-sent-to-agent`, `post-review-v2`, etc. This gives you a clean restore point if the agent's output disappoints.
> - **Never force-merge if there are conflicts** — take 2 minutes to resolve them properly. Garbage-in = garbage-out for the agent.

---

## 3.6 AI Review Pipeline

The AI Review Pipeline uses Claude to automatically improve your prompts. It requires a Claude API key stored in your browser (entered once, persisted in `localStorage`).

Three review actions are available:

### 🔧 Enhance — Add What's Missing

**What it does:** Analyses your prompt for missing edge cases, error handling, loading/empty/error states, accessibility requirements, and data validation. Adds the missing details without removing anything you wrote.

**When to use:** After finishing a first draft of a prompt. Run Enhance when you want the AI agent to produce more robust, production-ready code.

**What it adds:**
- Error handling for every async operation
- Empty state for lists (no data message)
- Loading state for data fetches
- Input validation for user-submitted data
- Accessibility: content descriptions, contrast ratios, touch target sizes
- Edge cases: null values, network failures, permission denials

**All additions are marked** with `<!-- ENHANCED: reason -->...<!-- /ENHANCED -->` so you can see exactly what was added.

**Step by step:**
1. Click `✦ Review ▾` → `🔧 Enhance`
2. The review modal opens:
   - **Additional instructions** (optional): e.g., `Focus on offline error handling`
   - **Claude API Key** (required if not stored): enter your key — it is stored in localStorage only, never sent to the server
   - **Estimated cost** shown in INR
3. Click **Start Review**
4. A spinner shows while Claude processes (10–30 seconds)
5. The Review page opens with a Before/After comparison
6. Review what was added, then choose:
   - **Accept All** — apply all enhancements
   - **Accept Selected** — check specific sections to accept
   - **Reject** — discard all changes

### ⚡ Optimize — Reduce Token Count

**What it does:** Rewrites your prompt to be more concise without losing any technical meaning. Removes redundancy, consolidates overlapping instructions, replaces verbose descriptions with precise bullet points.

**When to use:** When your prompt is over 3,000 tokens. Run Optimize BEFORE Enhance (you'll pay less for the enhancement if the base is already lean).

**What it preserves:** All technical requirements, UI colours, hex codes, feature names, business logic, constraints. Only removes filler and repetition.

**First line of the optimized result:** `<!-- TOKEN_REDUCTION: 23% -->` — tells you the savings upfront.

**Step by step:**
1. Click `✦ Review ▾` → `⚡ Optimize`
2. Modal opens:
   - **Additional instructions** (optional): e.g., `Aim for 20% reduction`
   - **Target reduction %** (optional): enter a number like `25`
   - **Claude API Key** if not stored
3. Click **Start Review**
4. The Review page shows the optimized version with token savings
5. Accept or reject

### 🎨 Detail UI — Expand Design Specifications

**What it does:** Takes vague UI descriptions and expands them into precise, implementation-ready specifications. Adds exact hex codes, font sizes, spacing values, border radii, icon sizes, and component states.

**When to use:** After writing the first draft of a Screen prompt. Run Detail UI when your `## UI Details` section is minimal and you want the agent to produce pixel-perfect output.

**What it adds:**
- Complete colour palette with hex codes for every element
- Typography: font sizes (sp) and weights for each text level
- Spacing: margins and padding (dp) for each component
- Border radius values
- Icon sizes and colours
- Touch target sizes (minimum 48dp)
- `### Component States` subsection: default/pressed/focused/disabled colours
- `### Animations & Transitions` subsection: duration, easing, what animates

**Step by step:**
1. Click `✦ Review ▾` → `🎨 Detail UI`
2. Modal opens:
   - **Design framework / platform** (optional): e.g., `Material 3`, `Cupertino`, `Tailwind CSS`
   - **Claude API Key** if not stored
3. Click **Start Review**
4. Review the expanded UI details, accept or reject

### Viewing Review History

Click `✦ Review ▾` → `📋 Review History` to open the **Review** tab in the right panel. Every review shows:
- Action icon and name
- When it was run (relative time)
- Cost in INR
- Status: ✅ Accepted / ❌ Rejected / ⏳ Pending

> 📋 **SOP — AI Review Best Practices**
>
> **Recommended order:** Optimize → Enhance → Detail UI
> 1. **Optimize first** — cut tokens in the base prompt before expanding it. This keeps costs lower and the enhanced prompt leaner.
> 2. **Enhance second** — add all missing robustness details to the lean base.
> 3. **Detail UI last** — only after the logic is finalised, expand the visual specifications.
>
> **Cost expectations:**
> - Optimize on a 2,000-token prompt: ~₹0.10–0.30
> - Enhance on a 2,000-token prompt: ~₹0.20–0.50
> - Detail UI on a 2,000-token prompt: ~₹0.15–0.35
>
> **Accept selectively:** You don't have to accept all changes. If the optimizer removed something important, accept only the sections that improved.
>
> **Re-review after major edits:** If you heavily rewrite a prompt after a review, run the review again — the previous enhancements may no longer apply.

---

## 3.7 Token Estimation and Budget Tracking

### Reading the Tokens Tab

Open any phase in the editor and click the **Tokens** tab in the right panel.

**Token breakdown explained:**

| Row | Meaning |
|---|---|
| Prompt only | Tokens in the phase's own markdown file |
| + Context | Tokens added for project description, tech stack injection |
| + Dependencies | Tokens from completed upstream phase prompts (included for agent context) |
| **Total to agent** | The actual number of tokens sent when this prompt is used |

The **Total to agent** is what matters for model limits and cost calculations.

**Budget indicator:**
- Green bar (0–60% of model limit): comfortable range
- Yellow bar (60–80%): approaching limit, consider optimizing
- Red bar (80–100%): near or over limit, must optimize before using

### Model Comparison Modal

Click **Compare Models** in the Tokens tab to see a table:

| Model | Tokens | Cost (USD) | Cost (INR) | Fits? |
|---|---|---|---|---|
| Claude Sonnet 4.6 | 3,450 | $0.0000104 | ₹0.0009 | ✅ |
| Claude Opus 4.6 | 3,450 | $0.0000518 | ₹0.0043 | ✅ |
| Claude Haiku 4.5 | 3,450 | $0.0000028 | ₹0.0002 | ✅ |

Use this to pick the cheapest model that fits your context window.

### Token Dashboard (Project-Wide)

Navigate to `/project/{slug}/tokens` or click **Dashboard ↗** in the Tokens tab.

The Token Dashboard shows:
- **Project Total Card** — total tokens across all phases, total estimated cost
- **Per-Phase Breakdown** — horizontal bar chart; phases with the most tokens shown prominently
- **Token History Chart** — select a phase to see how its token count changed over commits
- **Cost Summary** — total estimated cost (input + output), broken down per phase
- **Optimization Tips** — auto-generated suggestions (e.g., `phase_04 is 40% of total tokens — consider splitting it`)

### Setting Model Preference

Each project has a default model used for budget alerts and cost estimates.

**Web UI:** From the Token Dashboard, use the model selector dropdown in the header.

**MCP:**
```
set_model_preference("my-project", "claude-haiku-4-5")
```

Available models: `claude-sonnet-4-6`, `claude-opus-4-6`, `claude-haiku-4-5`

> 📋 **SOP — Token Management Best Practices**
>
> - **Set model preference first.** Before writing prompts, decide which Claude model you'll use for coding. Set it as the project preference so budget alerts are accurate.
> - **Watch the Total to agent number, not Prompt only.** A 1,000-token prompt with five completed dependencies can become 8,000 tokens when the agent actually runs it.
> - **Target 2,000–5,000 tokens per prompt** (prompt-only). At this range, you have plenty of room for context and dependencies without hitting limits.
> - **Run Optimize when a prompt exceeds 4,000 tokens.** A 30% reduction is common and the agent produces identical code.
> - **Use the Token Dashboard weekly** on large projects to spot which phases are ballooning.
> - **Use Haiku for less complex screens** (simple list screens, settings, dialogs). Save Sonnet/Opus for the architecture and complex feature phases.

---

## 3.8 Story Mode

Story Mode converts a technical prompt into a plain-English explanation — useful for stakeholder reviews, design sessions, or simply understanding what a phase does without reading the full prompt.

### Generating a Story

**From the editor:**
1. In the top bar, click **Story** (the toggle next to the Prompt/Story selector)
2. You are taken to the Story viewer for this phase
3. If no story exists: click **📖 Generate Story**
4. Enter your Claude API key if prompted (stored in localStorage)
5. Click **Generate** — Claude reads the prompt and writes a plain-English summary (10–30 seconds)

**From the Project Detail page:**
- Each phase card shows a 📖 icon if a story exists
- Click the icon or the phase name → Story link to open the story viewer

**Via MCP:**
```
generate_story("my-project", "phase_03", "sk-ant-your-api-key")
```

### Reading a Story

The story viewer shows the generated explanation in Markdown, typically covering:
- What this screen/feature does
- Why it exists in the app
- How it works (in non-technical terms)
- What the user sees and experiences
- Key design decisions made

The story is stored alongside the prompt and does not replace it.

### Outdated Story Warning

If you edit the phase prompt after generating a story, the story viewer shows a warning banner:
> ⚠️ This story may be outdated — the prompt was updated after this story was generated.

Click **Regenerate Story** to update it.

### Checking Story Status

On the **Project Detail** page, each phase card shows a 📖 icon if a story has been generated, and a ⚠️ badge if the story is outdated.

**Via MCP:**
```
list_story_status("my-project")
```
Returns a table showing which phases have stories, which are current, and which are outdated.

> 📋 **SOP — Story Mode Best Practices**
>
> - **Generate stories after a phase prompt is finalised** — not during drafting. A story based on a half-written prompt is misleading.
> - **Regenerate when you run an Enhance or Detail UI review** — those reviews add significant content that the story should reflect.
> - **Use stories for design reviews** — share the story page URL with designers or product managers who don't read Markdown.
> - **Stories are optional** — they add cost per generation (typically ₹0.05–0.15 each). Generate them only for phases where stakeholder alignment matters.

---

## 3.9 Handoff Generator and Agent Sessions

The Handoff Generator solves the hardest problem in multi-session AI development: when you hit the context limit, or when you switch from one AI agent to another, how do you transfer all the context without losing anything?

### What a Handoff Produces

Every handoff creates two documents:

**Transition Document** — A comprehensive status report for human or agent review. Contains:
- Project summary and tech stack
- Complete phase status table (completed / in progress / locked)
- Summary of what each completed phase produced
- Key architectural decisions extracted from prompts
- Branch and tag state
- Recent commits
- Agent session history
- Recommended next steps

**Resumable Prompt** — A self-contained Markdown block that the next agent can paste as its first message. Contains:
- Project context (name, description, tech stack)
- Current phase prompt (full content)
- Summaries of all completed dependency phases
- Active session context
- The exact next step to take

### Trigger Reasons

When creating a handoff, choose the reason that applies:

| Reason | When to Use |
|---|---|
| **Token limit reached** | Your current session is approaching the context limit |
| **Switching to a different agent** | Moving from Claude Code to Claude Desktop, or to a different tool |
| **Session ended / taking a break** | Ending a work session, picking up tomorrow |
| **Manual checkpoint** | Saving a clean record of where things stand |

### Creating a Handoff (Web UI)

**Quick way — from inside the editor:**
1. Click `🔄 Handoff` in the top bar
2. A quick handoff modal appears
3. Choose Full or Compact prompt
4. Click **Generate & Copy** — the resumable prompt is copied to your clipboard instantly
5. Paste it as the first message to your next AI agent

**Full way — Handoff page:**
1. Navigate to `/project/{slug}/handoff` or click **🔄 New Handoff** on the Project Detail page
2. Fill in the form:
   - **Why are you creating this handoff?** — select the trigger reason
   - **What phase was active?** — select the phase you were working on
   - **What was being worked on?** — describe the specific task, e.g. `Implementing the login button click handler`
   - **Additional notes** — any context the next agent should know
   - **Model for token estimation** — the model the next agent will use
3. Click **Preview** to see the generated transition document and resumable prompt (with token counts)
4. Click **Create Handoff** to save it and get export options
5. Use the Copy buttons to copy the transition doc or resumable prompt
6. Use the **Export** buttons to download `.md` files

### Full vs. Compact Resumable Prompt

| Version | Content | Token Count | Best For |
|---|---|---|---|
| **Full** | Complete context with all dependency phase prompts | 3,000–8,000 tokens | Starting a fresh agent session with full context |
| **Compact** | Minimal context — project summary + current phase only | 500–1,500 tokens | When the next session's context limit is already tight |

### Using the Resumable Prompt

1. Copy the resumable prompt (Full or Compact)
2. Open a new Claude Code, Claude Desktop, or any Claude session
3. Paste the resumable prompt as your **first message**
4. The agent now has complete context and can continue immediately

### Agent Sessions

Sessions track which phases an agent worked on and link to handoffs.

**Starting a session:**
1. On the Project Detail page, in the **Agent Continuity** section, click **Start Session** (or use the sessions page)
2. Optionally name the session (e.g., `Claude Code Session — Home Screen`)
3. The session is now active

**Viewing active session:**
- The Project Detail page shows the active session in the **Agent Continuity** panel with a pulsing green dot
- The panel shows session name, start time, and agent type

**Session timeline:**
Navigate to `/project/{slug}/sessions` to see a full timeline of all past sessions with start/end times, which phases were worked on, and links to associated handoffs.

> 📋 **SOP — Handoff Best Practices**
>
> 1. **Generate a handoff proactively** — don't wait until you've hit the limit and the agent is degrading. At 70% context usage, generate the handoff.
> 2. **Always include the active task.** The resumable prompt is much more useful with a specific task description like `"Implementing the RecyclerView adapter for WorkoutListScreen"` than just a phase name.
> 3. **Use the Full prompt** for the first handoff in a project, **Compact** for later handoffs when the next session will have many prompts loaded.
> 4. **Start a session at the beginning of each work period.** Even if you don't generate a handoff, the session record is useful for tracking progress.
> 5. **The transition document is for you (the developer)** — it's the human-readable status report. The resumable prompt is for the next agent.
> 6. **Tag the current commit before generating a handoff** — this gives you a clean restore point that matches the handoff state.

---

## 3.10 MCP Server — Claude Desktop Integration

The MCP server lets you use all Prompt Manager features through a natural language conversation with Claude in Claude Desktop.

### Setup (One-Time)

See [Section 3.1 Getting Started](#31-getting-started) for the full setup steps.

After setup, when you open Claude Desktop you will see a 🔧 icon indicating MCP tools are available.

### First Conversation

```
You: List all my Prompt Manager projects
Claude: [calls list_projects]
       Here are your projects:
       - Saithanyam Fitness App (saithanyam-fitness-app): 8/12 phases completed
       - Habit Tracker (habit-tracker): 3/7 phases completed
```

### One-Shot Project Creation

The most powerful MCP workflow — describe your app idea and Claude creates the entire project:

```
You: I want to build a meditation app for Android. Features: 
     breathing exercises, meditation timer, streak tracking, 
     calming sounds library, progress stats. Dark minimal theme.
     Tech stack: Kotlin, Jetpack Compose, Room DB.
     
Claude: [calls create_full_project_from_idea]
        🚀 Project `Meditation App` is ready!
        
        7 phases created:
        - ✅ phase_01: Base Architecture (450 tk)
        - 🔒 phase_02: Data Layer (380 tk)
        - 🔒 phase_03: Home Screen (520 tk)
        ...
        
        Total: 3,240 tokens | Est. cost: $0.0097 (₹0.82)
        
        Web UI: http://localhost:8000/project/meditation-app
```

### Common MCP Conversations

**Reading a prompt:**
```
You: Show me the prompt for phase_03 of my Saithanyam project
Claude: [calls read_prompt("saithanyam-fitness-app", "phase_03")]
        # Home Screen
        Tokens: 1,243 | Words: 412 | Sections: 6
        ---
        [full prompt content]
```

**Updating a section:**
```
You: Add offline support to the Constraints section of phase_04
Claude: [calls write_prompt_section("saithanyam-fitness-app", "phase_04",
         "Constraints", "...updated constraints with offline...")]
        Updated section **Constraints** in `phase_04`
```

**Running a review:**
```
You: Enhance the prompt for phase_03, my API key is sk-ant-...
Claude: [calls enhance_prompt(...)]
        Prompt enhanced for phase_03!
        Enhancements added (5):
        - error_handling: Added retry logic for workout fetch
        - empty_state: Added empty state when no workouts exist
        ...
        Use apply_review with action='enhance' to accept changes.
```

**Getting a resumable prompt:**
```
You: I'm about to hit my context limit working on phase_05.
     Generate a handoff for me.
Claude: [calls generate_handoff("saithanyam-fitness-app", 
         trigger_reason="token_limit", active_phase_id="phase_05",
         active_task="Implementing the progress chart composable")]
        Handoff generated! (ID: 7)
        
        Transition doc: 2,100 tokens
        Resumable prompt: 4,350 tokens
        
        [calls get_resumable_prompt to retrieve the text]
        
        Here's your resumable prompt — paste this as your 
        first message in the new session:
        
        [full resumable prompt text]
```

> 📋 **SOP — MCP Conversation Best Practices**
>
> - **Always start with `list_projects`** in a new session to orient Claude to your current state.
> - **Use `get_project` before editing** — it shows all phases and their status so Claude can reference phase IDs accurately.
> - **Specify phase IDs explicitly** — say `phase_03` not `the home screen phase`. Claude will look up the correct ID.
> - **For batch operations**, ask Claude to `auto_generate_all_prompts` after creating a project — it processes all phases in one go.
> - **For reviews via MCP**, provide your API key in the message. It is passed directly to the service and never stored on the server.
> - **Use MCP for creation, Web UI for editing.** MCP is best for scaffolding projects quickly. The Web UI with its editor, preview, and section navigator is better for fine-tuning individual prompts.

---

## 3.11 Auto-Generation Tools

Auto-generation tools create phase plans and prompt content automatically. These are MCP-only tools.

### `create_full_project_from_idea` — One-Shot Complete Project

Creates a project, generates a full phase plan, and writes complete prompts for every phase — all from a single description.

**Parameters:**
| Parameter | Description | Example |
|---|---|---|
| `app_name` | App name | `"Workout Tracker"` |
| `app_description` | Detailed description | `"Android app for logging workouts..."` |
| `tech_stack` | Comma-separated | `"Kotlin, Jetpack Compose, Room DB"` |
| `target_platform` | `"android"` / `"ios"` / `"web"` / `"cross_platform"` | `"android"` |
| `complexity` | `"simple"` (3–5 phases) / `"medium"` (5–10) / `"complex"` (10–15) | `"medium"` |
| `colors` | Optional design colors | `"primary:#6200EE, background:#121212"` |
| `ui_style` | Optional style guidance | `"Material 3 dark theme"` |

**What it generates:**
1. Project with name, description, tech stack
2. Phase plan tailored to the app description (Base Architecture → Data Layer → Screens → Features → Polish)
3. Complete prompts for every phase using the appropriate template
4. All phases committed to version history

**What makes a good description for auto-generation:**
- Name specific screens: `home screen with workout list`, `progress charts screen`, `settings screen`
- Name specific features: `user authentication with Google`, `offline sync`, `push notifications`
- Mention data storage: `local Room database`, `Firebase backend`
- Mention integrations: `Retrofit for API calls`, `Google Maps for location`

The auto-generator uses keyword detection to create the right mix of architecture, data, screen, and feature phases.

### `auto_generate_project_plan` — For Existing Projects

Generates a phase plan for a project that already exists but has no phases yet.

```
auto_generate_project_plan(
    project_slug="my-app",
    app_description="...",
    target_platform="android",
    complexity="medium"
)
```

Use this when you created a project manually and want the AI to plan the phases.

### `auto_generate_phase_prompt` — Single Phase

Generates a complete, structured prompt for one specific phase. The generated prompt uses the project's design system, completed dependency summaries, and the phase's description.

```
auto_generate_phase_prompt(
    project_slug="my-app",
    phase_id="phase_03",
    additional_details="Focus on pull-to-refresh and infinite scroll",
    ui_style="Material 3 with glassmorphism cards"
)
```

Use this after manually creating a phase and wanting an AI-drafted starting point.

### `auto_generate_all_prompts` — Batch

Generates prompts for all phases that are currently empty. Processes in dependency order so each phase's prompt can reference completed earlier ones.

```
auto_generate_all_prompts(
    project_slug="my-app",
    ui_style="Minimal dark theme"
)
```

Reports which phases were generated and which were skipped (because they already have content).

> 📋 **SOP — Auto-Generation Best Practices**
>
> 1. **Treat auto-generated prompts as first drafts.** They provide the correct structure and reasonable content, but they need your review before sending to a coding agent.
> 2. **The richer the app description, the better the phase plan.** A one-sentence description produces a generic plan. A paragraph describing screens, features, and data produces a targeted one.
> 3. **Run `auto_generate_all_prompts` then review with `read_prompt` on each phase.** Identify any section that needs expansion and use `write_prompt_section` to improve it.
> 4. **Run Enhance on complex phases** after auto-generation — the auto-generator writes solid structures but can miss edge cases.
> 5. **Use `ui_style` to steer the visual output.** `"Material 3 dark theme"` produces prompts with Material 3 component references; `"Glassmorphism iOS style"` produces a very different set of UI specifications.
> 6. **For `complexity`:** Use `simple` for utility apps (timer, calculator, converter). Use `medium` for standard apps (social, fitness, todo). Use `complex` for apps with many screens, backend integration, and rich features.

---

# Part 4 — Master SOP: Complete Project Workflow

This is the end-to-end best-practice workflow combining all features. Follow this for every new app project.

---

### Stage 1: Project Creation (5 minutes)

**Goal:** Get a fully scaffolded project with all phases and prompt stubs.

**Option A — MCP One-Shot (recommended for new projects):**

In Claude Desktop:
```
I want to build [describe your app in detail — include every screen,
every feature, the data storage approach, any APIs, and the platform].
Tech stack: [your stack].
UI style: [e.g., Material 3 dark theme].
Create a complete project with all phases and prompts.
```

Claude calls `create_full_project_from_idea` and returns a full project in 30–60 seconds.

**Option B — Web UI Manual:**
1. Dashboard → `+ New Project` → fill form → Create
2. Project Detail → `+ Add Phase` → repeat for each development stage
3. Apply templates on each phase in the editor

**Checklist after creation:**
- [ ] Project name and description are accurate
- [ ] Tech stack is complete and specific
- [ ] Phase names are descriptive (not "Phase 1", "Phase 2")
- [ ] Dependencies are set correctly (Architecture before Data before Screens)
- [ ] Each phase has a template applied

---

### Stage 2: Prompt Refinement (30–60 minutes)

**Goal:** Make every prompt production-ready before sending any of them to a coding agent.

For each phase, in dependency order:

**Step 1 — Review the auto-generated prompt**
```
read_prompt("my-app", "phase_01")
```
Or open it in the Web UI editor. Check: does the structure make sense? Are the features specific?

**Step 2 — Inject context**
```
inject_context("my-app", "phase_01")
```
Or `Ctrl+Shift+I` in the editor. This fills the `## Context` section with project info and completed phase summaries.

**Step 3 — Customize the prompt**
Edit sections that need improvement:
- Add specific file names to Expected Output
- Make Feature bullets more precise
- Add platform-specific constraints
- Correct any colours or UI specifics

**Step 4 — Optimize (if token count > 3,000)**
```
optimize_prompt("my-app", "phase_01", api_key="sk-ant-...")
```
Accept if it saves 20%+ without losing meaning.

**Step 5 — Enhance**
```
enhance_prompt("my-app", "phase_01", api_key="sk-ant-...")
```
Accept the enhancements that are relevant. Reject any that are too generic.

**Step 6 — Commit the final version**
`Ctrl+Shift+S` → enter message `"Final draft — ready for agent"` → Create Commit

**Step 7 — Tag the commit**
Right-click the latest commit in the History tab → `Create Tag` → name it `ready-v1`

---

### Stage 3: Running a Phase (per phase)

**Goal:** Hand the prompt to an AI coding agent and get clean, complete code output.

1. **Open the phase** in the editor
2. **Copy the full prompt** (Ctrl+A, Ctrl+C in the editor textarea)
3. **Open your AI coding agent** (Claude Code, Claude Desktop in a new session, Cursor, etc.)
4. **Paste the prompt** as the first message — or, if using Claude Code with MCP, ask it to `read_prompt("my-app", "phase_01")` and proceed from there
5. **Work with the agent** until it produces the expected output files
6. **When the agent says the completion marker** (`"phase_01 code complete"`), the phase is done
7. **Return to Prompt Manager** — open the phase in the editor
8. **Mark the phase as completed:**
   - The completed banner appears automatically if you used the completion marker
   - Or manually set it via the editor status
9. **Commit the final state** of the prompt with message `"Agent completed phase_01"`
10. **The next dependent phase unlocks automatically**

---

### Stage 4: Agent Continuity (between sessions)

**Goal:** Never lose context when switching sessions or hitting the context limit.

**When to generate a handoff:**
- Context usage reaches ~70%
- Switching from one agent/tool to another
- Ending a work session

**Handoff procedure:**
1. In the current agent session, note the exact task in progress
2. In Prompt Manager editor → click `🔄 Handoff`
3. Select reason (`token_limit` / `agent_switch` / `session_end`)
4. Enter the active phase and current task description
5. Choose Full or Compact resumable prompt
6. Click **Generate & Copy**
7. In the new agent session → paste as first message
8. Continue from where you left off

**MCP shortcut:**
```
Generate a handoff for phase_05. I was implementing the progress chart composable.
```

---

### Stage 5: Progress Tracking and Maintenance

**Goal:** Keep the project organised as it grows.

**Weekly tasks:**
- Check the Token Dashboard — identify phases growing too large
- Run Optimize on any prompt over 4,000 tokens
- Tag stable versions after each phase completion: `phase_01-complete`, `phase_02-complete`
- Regenerate stories for any phase marked as outdated
- Review agent session timeline to track overall progress

**When branching:**
- Create a branch before any experimental prompt rewrite: `create_branch "experiment-redesign"`
- Merge back to main only after validating the output is better
- Delete stale branches: `delete_branch` in the History page branch dropdown

---

### Stage 6: Project Completion

**Goal:** Close out the project cleanly.

1. Mark all phases as **Completed**
2. Run a final `get_project_token_summary` — document the total tokens and cost
3. Generate a final handoff with trigger reason `session_end` — this becomes the project's completion record
4. Tag the final commit on each phase: `final-complete`
5. The project remains in Prompt Manager as a reference for future similar projects

---

# Appendix A — Keyboard Shortcuts

| Shortcut | Location | Action |
|---|---|---|
| `Ctrl+S` | Editor | Save prompt (no commit) |
| `Ctrl+Shift+S` | Editor | Save & Commit (opens commit dialog) |
| `Ctrl+Shift+I` | Editor | Inject project context into `## Context` |
| `Ctrl+B` | Editor | Bold — wraps selection in `**...**` |
| `Tab` | Editor | Indent (2 spaces) |
| Click section | Section Navigator | Jump to that section in editor |
| Drag `⠿` handle | Section Navigator | Reorder sections in prompt |
| Right-click commit | History Tab | View Diff / Rollback / Create Tag |
| `Escape` | Any modal | Close modal or dropdown |

---

# Appendix B — All 44 MCP Tools Reference

### Project Tools

| Tool | Parameters | What It Does |
|---|---|---|
| `list_projects` | — | List all projects with phase counts |
| `create_project` | name, description, tech_stack, colors?, icons? | Create a new project |
| `get_project` | slug | Full project details including all phases |
| `update_project` | slug, description?, tech_stack?, colors? | Update project metadata |
| `delete_project` | slug, confirm | Delete project (set confirm=True to execute) |

### Phase Tools

| Tool | Parameters | What It Does |
|---|---|---|
| `add_phase` | project_slug, name, description?, depends_on?, template? | Add one phase |
| `add_multiple_phases` | project_slug, phases_json | Add multiple phases from JSON array |
| `list_phases` | project_slug | List all phases with status and dependencies |
| `update_phase_status` | project_slug, phase_id, status | Set status to locked / in_progress / completed |
| `reorder_phases` | project_slug, phase_ids | Reorder phases by providing new ID order |

### Prompt Tools

| Tool | Parameters | What It Does |
|---|---|---|
| `read_prompt` | project_slug, phase_id | Read current prompt with token count |
| `write_prompt` | project_slug, phase_id, content, commit?, commit_message? | Write or replace full prompt |
| `write_prompt_section` | project_slug, phase_id, section_title, section_content, commit? | Update one section only |
| `inject_context` | project_slug, phase_id | Fill Context section with project info and completed phase summaries |

### Auto-Generation Tools

| Tool | Parameters | What It Does |
|---|---|---|
| `create_full_project_from_idea` | app_name, app_description, tech_stack, target_platform?, complexity?, colors?, ui_style? | One-shot: creates project + phases + all prompts |
| `auto_generate_project_plan` | project_slug, app_description, target_platform?, complexity? | Generate phase plan for existing project |
| `auto_generate_phase_prompt` | project_slug, phase_id, additional_details?, ui_style? | Generate prompt for one phase |
| `auto_generate_all_prompts` | project_slug, ui_style? | Batch generate prompts for all empty phases |

### Version Tools

| Tool | Parameters | What It Does |
|---|---|---|
| `commit_prompt` | project_slug, phase_id, message? | Create a version commit |
| `get_version_history` | project_slug, phase_id?, limit? | View commit history |
| `diff_versions` | project_slug, old_hash, new_hash | Compare two commits |
| `rollback_prompt` | project_slug, phase_id, target_hash | Restore to a previous version |
| `create_tag` | project_slug, commit_hash, tag_name, message? | Tag a commit |
| `list_tags` | project_slug, phase_id? | List all tags |
| `create_branch` | project_slug, branch_name, phase_id?, from_branch? | Create a new branch |
| `switch_branch` | project_slug, branch_name, phase_id? | Switch to a different branch |
| `list_branches` | project_slug, phase_id? | List all branches |

### AI Review Tools *(require Claude API key)*

| Tool | Parameters | What It Does |
|---|---|---|
| `enhance_prompt` | project_slug, phase_id, api_key, model? | Add edge cases, error handling, accessibility |
| `optimize_prompt` | project_slug, phase_id, api_key, model? | Reduce tokens without losing meaning |
| `detail_ui_prompt` | project_slug, phase_id, api_key, model? | Expand UI specs with precise values |
| `apply_review` | project_slug, phase_id, action, mode? | Accept pending review changes |

### Token Tools

| Tool | Parameters | What It Does |
|---|---|---|
| `count_tokens` | project_slug, phase_id | Token count with section breakdown and cost |
| `get_project_token_summary` | project_slug | Project-wide token summary with tips |
| `compare_models` | project_slug, phase_id | Compare cost across all Claude models |
| `set_model_preference` | project_slug, model | Set default model for budget alerts |

### Story Tools *(require Claude API key)*

| Tool | Parameters | What It Does |
|---|---|---|
| `get_story` | project_slug, phase_id | Read existing story for a phase |
| `generate_story` | project_slug, phase_id, api_key | Generate plain-English story from prompt |
| `list_story_status` | project_slug | Show story status (missing / current / outdated) for all phases |

### Handoff Tools

| Tool | Parameters | What It Does |
|---|---|---|
| `generate_handoff` | project_slug, trigger_reason?, active_phase_id?, active_task?, notes?, model? | Create and save a full handoff |
| `get_resumable_prompt` | project_slug, phase_id?, compact?, model? | Get resumable prompt without saving |
| `list_handoffs` | project_slug | List all saved handoffs |
| `start_session` | project_slug, session_name?, agent_type?, model_used? | Start tracking an agent session |
| `get_active_session` | project_slug | Get current active session details |
| `list_sessions` | project_slug, limit? | List recent agent sessions |

---

# Appendix C — Prompt Template Structure

All templates follow this structure. The AI Review pipeline, context injection, and story generation all expect these exact section headings.

```markdown
# [Phase Name]

## Context
[Project background, what came before, what this phase does]

## UI Details
- Primary: #HEX
- Background: #HEX
- Surface: #HEX
- On Primary: #HEX
- On Background: #HEX
- Accent: #HEX
- Typography: Title 24sp Bold, Body 16sp Regular, Caption 12sp
- Icons: icon_name (#HEX), icon_name2 (#HEX)

## Features
1. [Feature one — specific behaviour]
2. [Feature two]
3. [Feature three]

## Logic
- [Data flow and state management]
- [Business rules and conditions]
- [Integration points with other phases]

## Constraints
- [Platform-specific rules]
- [Code quality rules]
- [Accessibility requirements]
- Agent confirmation: "[phase_id] code complete"

## Expected Output
- [File1.kt or Component1.tsx]
- [File2.kt]
- Agent confirmation: "[phase_id] code complete"
```

> 💡 **Color format:** The Colors tab in the editor only detects hex colors on lines matching `- Label: #HEX`. Use this format in `## UI Details` for swatches to appear automatically.

> 💡 **Completion marker:** The line `Agent confirmation: "phase_01 code complete"` should appear in both Constraints and Expected Output. It gives the coding agent a clear signal for when to stop and what to say.

---

*Prompt Manager — Built for developers who build with AI.*
