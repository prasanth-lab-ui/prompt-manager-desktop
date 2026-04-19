import sqlite3
from contextlib import contextmanager

from server.config import DB_PATH

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    tech_stack TEXT DEFAULT '[]',
    design_system TEXT DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS phases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    phase_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'locked',
    sort_order INTEGER NOT NULL DEFAULT 0,
    prompt_path TEXT NOT NULL,
    story_path TEXT DEFAULT NULL,
    token_estimate INTEGER DEFAULT NULL,
    completion_marker TEXT DEFAULT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(project_id, phase_id)
);

CREATE TABLE IF NOT EXISTS phase_dependencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phase_id INTEGER NOT NULL REFERENCES phases(id) ON DELETE CASCADE,
    depends_on_phase_id INTEGER NOT NULL REFERENCES phases(id) ON DELETE CASCADE,
    UNIQUE(phase_id, depends_on_phase_id)
);

CREATE TABLE IF NOT EXISTS commits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hash TEXT UNIQUE NOT NULL,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    phase_id INTEGER DEFAULT NULL REFERENCES phases(id) ON DELETE SET NULL,
    scope TEXT NOT NULL DEFAULT 'prompt',
    branch TEXT NOT NULL DEFAULT 'main',
    parent_hash TEXT DEFAULT NULL,
    message TEXT DEFAULT NULL,
    snapshot_path TEXT DEFAULT NULL,
    token_count INTEGER DEFAULT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS branches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    phase_id INTEGER DEFAULT NULL REFERENCES phases(id) ON DELETE SET NULL,
    scope TEXT NOT NULL DEFAULT 'prompt',
    name TEXT NOT NULL DEFAULT 'main',
    head_hash TEXT NOT NULL,
    is_current INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(project_id, phase_id, name)
);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    phase_id INTEGER DEFAULT NULL REFERENCES phases(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    commit_hash TEXT NOT NULL,
    message TEXT DEFAULT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(project_id, phase_id, name)
);

CREATE TABLE IF NOT EXISTS stories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    phase_id INTEGER NOT NULL REFERENCES phases(id) ON DELETE CASCADE,
    is_auto_generated INTEGER NOT NULL DEFAULT 1,
    last_generated_from_hash TEXT DEFAULT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(project_id, phase_id)
);

CREATE TABLE IF NOT EXISTS project_settings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER UNIQUE NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    model_preference TEXT NOT NULL DEFAULT 'claude-sonnet-4-6',
    auto_apply_max_lines INTEGER NOT NULL DEFAULT 10,
    auto_apply_categories TEXT NOT NULL DEFAULT '["color","spacing","text_copy"]',
    approval_required TEXT NOT NULL DEFAULT '["logic","architecture","new_feature","delete"]',
    custom_rules TEXT NOT NULL DEFAULT '[]',
    token_budget_alert INTEGER NOT NULL DEFAULT 50000
);

CREATE TABLE IF NOT EXISTS merge_state (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    phase_id INTEGER DEFAULT NULL REFERENCES phases(id) ON DELETE SET NULL,
    source_branch TEXT NOT NULL,
    target_branch TEXT NOT NULL,
    base_hash TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    target_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'in_progress',
    conflicts_json TEXT DEFAULT '[]',
    resolved_content TEXT DEFAULT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_phases_project ON phases(project_id);
CREATE INDEX IF NOT EXISTS idx_commits_project ON commits(project_id);
CREATE INDEX IF NOT EXISTS idx_commits_phase ON commits(phase_id);
CREATE INDEX IF NOT EXISTS idx_branches_project ON branches(project_id);
CREATE INDEX IF NOT EXISTS idx_tags_project ON tags(project_id);
CREATE INDEX IF NOT EXISTS idx_merge_state_project ON merge_state(project_id);

CREATE TABLE IF NOT EXISTS review_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    phase_id INTEGER DEFAULT NULL REFERENCES phases(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    model TEXT NOT NULL DEFAULT 'claude-sonnet-4-6',
    cost_usd REAL NOT NULL DEFAULT 0,
    accepted INTEGER DEFAULT NULL,
    token_delta INTEGER DEFAULT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_review_history_project ON review_history(project_id);

CREATE TABLE IF NOT EXISTS handoffs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    trigger_reason TEXT NOT NULL,
    active_phase_id INTEGER DEFAULT NULL REFERENCES phases(id) ON DELETE SET NULL,
    active_task TEXT DEFAULT NULL,
    transition_doc TEXT NOT NULL,
    resumable_prompt TEXT NOT NULL,
    transition_tokens INTEGER NOT NULL DEFAULT 0,
    resumable_tokens INTEGER NOT NULL DEFAULT 0,
    model TEXT NOT NULL DEFAULT 'claude-sonnet-4-6',
    snapshot_data TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_handoffs_project ON handoffs(project_id);

CREATE TABLE IF NOT EXISTS agent_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    session_name TEXT DEFAULT NULL,
    agent_type TEXT NOT NULL DEFAULT 'claude_code',
    model_used TEXT DEFAULT NULL,
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    ended_at TEXT DEFAULT NULL,
    phases_worked TEXT NOT NULL DEFAULT '[]',
    commits_made TEXT NOT NULL DEFAULT '[]',
    handoff_id INTEGER DEFAULT NULL REFERENCES handoffs(id),
    notes TEXT DEFAULT NULL,
    status TEXT NOT NULL DEFAULT 'active'
);

CREATE INDEX IF NOT EXISTS idx_agent_sessions_project ON agent_sessions(project_id);
"""


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


MERGE_STATE_SQL = """
CREATE TABLE IF NOT EXISTS merge_state (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    phase_id INTEGER DEFAULT NULL REFERENCES phases(id) ON DELETE SET NULL,
    source_branch TEXT NOT NULL,
    target_branch TEXT NOT NULL,
    base_hash TEXT NOT NULL DEFAULT '',
    source_hash TEXT NOT NULL DEFAULT '',
    target_hash TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'in_progress',
    conflicts_json TEXT DEFAULT '[]',
    resolved_content TEXT DEFAULT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(SCHEMA_SQL)
        conn.executescript(MERGE_STATE_SQL)
    # Migrations: add columns that may not exist in older DBs
    with get_db() as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(commits)")}
        if "merge_parent_hash" not in cols:
            conn.execute("ALTER TABLE commits ADD COLUMN merge_parent_hash TEXT DEFAULT NULL")
    # Phase 9 migrations: handoffs and agent_sessions tables
    with get_db() as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "handoffs" not in tables:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS handoffs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    trigger_reason TEXT NOT NULL,
                    active_phase_id INTEGER DEFAULT NULL REFERENCES phases(id) ON DELETE SET NULL,
                    active_task TEXT DEFAULT NULL,
                    transition_doc TEXT NOT NULL,
                    resumable_prompt TEXT NOT NULL,
                    transition_tokens INTEGER NOT NULL DEFAULT 0,
                    resumable_tokens INTEGER NOT NULL DEFAULT 0,
                    model TEXT NOT NULL DEFAULT 'claude-sonnet-4-6',
                    snapshot_data TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                CREATE INDEX IF NOT EXISTS idx_handoffs_project ON handoffs(project_id);
            """)
        if "agent_sessions" not in tables:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS agent_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    session_name TEXT DEFAULT NULL,
                    agent_type TEXT NOT NULL DEFAULT 'claude_code',
                    model_used TEXT DEFAULT NULL,
                    started_at TEXT NOT NULL DEFAULT (datetime('now')),
                    ended_at TEXT DEFAULT NULL,
                    phases_worked TEXT NOT NULL DEFAULT '[]',
                    commits_made TEXT NOT NULL DEFAULT '[]',
                    handoff_id INTEGER DEFAULT NULL REFERENCES handoffs(id),
                    notes TEXT DEFAULT NULL,
                    status TEXT NOT NULL DEFAULT 'active'
                );
                CREATE INDEX IF NOT EXISTS idx_agent_sessions_project ON agent_sessions(project_id);
            """)
