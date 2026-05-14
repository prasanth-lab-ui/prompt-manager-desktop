import json
from pathlib import Path
from typing import Optional

import tiktoken

from server.config import PROJECTS_DIR
from server.database.db import get_db

CLAUDE_MODELS: dict[str, dict] = {
    "claude-sonnet-4-6": {
        "display_name": "Claude Sonnet 4.6",
        "max_input_tokens": 200000,
        "max_output_tokens": 64000,
        "input_price_per_mtok": 3.00,
        "output_price_per_mtok": 15.00,
        "tier": "mid",
    },
    "claude-opus-4-6": {
        "display_name": "Claude Opus 4.6",
        "max_input_tokens": 200000,
        "max_output_tokens": 32000,
        "input_price_per_mtok": 15.00,
        "output_price_per_mtok": 75.00,
        "tier": "high",
    },
    "claude-haiku-4-5": {
        "display_name": "Claude Haiku 4.5",
        "max_input_tokens": 200000,
        "max_output_tokens": 8192,
        "input_price_per_mtok": 0.80,
        "output_price_per_mtok": 4.00,
        "tier": "low",
    },
}

USD_TO_INR = 84.0

_ENCODING = None


def _get_encoding() -> tiktoken.Encoding:
    global _ENCODING
    if _ENCODING is None:
        _ENCODING = tiktoken.get_encoding("cl100k_base")
    return _ENCODING


def count_tokens(content: str, model: str = "claude-sonnet-4-6") -> dict:
    model_info = CLAUDE_MODELS.get(model, CLAUDE_MODELS["claude-sonnet-4-6"])
    max_input = model_info["max_input_tokens"]
    price_per_mtok = model_info["input_price_per_mtok"]

    if not content or not content.strip():
        return {
            "token_count": 0,
            "token_count_min": 0,
            "token_count_max": 0,
            "character_count": 0,
            "word_count": 0,
            "line_count": 0,
            "model": model,
            "model_display": model_info["display_name"],
            "max_input_tokens": max_input,
            "percentage_of_limit": 0.0,
            "remaining_tokens": max_input,
            "cost_estimate_usd": 0.0,
            "cost_estimate_inr": 0.0,
        }

    enc = _get_encoding()
    token_count = len(enc.encode(content))

    cost_usd = (token_count / 1_000_000) * price_per_mtok

    return {
        "token_count": token_count,
        "token_count_min": int(token_count * 0.90),
        "token_count_max": int(token_count * 1.05),
        "character_count": len(content),
        "word_count": len(content.split()),
        "line_count": content.count("\n") + 1,
        "model": model,
        "model_display": model_info["display_name"],
        "max_input_tokens": max_input,
        "percentage_of_limit": round((token_count / max_input) * 100, 2),
        "remaining_tokens": max_input - token_count,
        "cost_estimate_usd": round(cost_usd, 6),
        "cost_estimate_inr": round(cost_usd * USD_TO_INR, 4),
    }


def count_tokens_by_section(content: str, model: str = "claude-sonnet-4-6") -> dict:
    from server.services.prompt_service import parse_sections

    sections = parse_sections(content)
    enc = _get_encoding()
    section_counts = []
    total_tokens = 0

    for s in sections:
        section_text = f"## {s['title']}\n{s['content']}"
        tokens = len(enc.encode(section_text))
        total_tokens += tokens
        section_counts.append({
            "title": s["title"],
            "token_count": tokens,
            "percentage": 0.0,
            "line_count": s["content"].count("\n") + 1,
            "word_count": len(s["content"].split()),
        })

    for sc in section_counts:
        sc["percentage"] = round((sc["token_count"] / total_tokens * 100), 1) if total_tokens > 0 else 0.0

    heaviest = sorted(section_counts, key=lambda x: x["token_count"], reverse=True)

    return {
        "total_tokens": total_tokens,
        "sections": section_counts,
        "heaviest_sections": heaviest,
        "section_count": len(section_counts),
        "model": model,
    }


def _build_context_block(project_slug: str) -> str:
    with get_db() as conn:
        project = conn.execute(
            "SELECT * FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            return ""
        proj = dict(project)

        phases_rows = conn.execute(
            "SELECT phase_id, name, status FROM phases WHERE project_id = ? ORDER BY sort_order",
            (proj["id"],),
        ).fetchall()

    ts = json.loads(proj["tech_stack"] or "[]")
    tech_stack = ", ".join(ts) or "Not specified"

    ds = json.loads(proj["design_system"] or "{}")
    colors = ds.get("colors", {})
    color_str = (
        " | ".join(f"{k}: {v}" for k, v in colors.items()) if colors else "Not defined"
    )

    completed = [r for r in phases_rows if r["status"] == "completed"]
    completed_str = (
        ", ".join(f'{r["phase_id"]} ({r["name"]})' for r in completed) if completed else "None"
    )

    return (
        f"## Context\n"
        f"**Project:** {proj['name']} — {proj['description']}\n"
        f"**Tech Stack:** {tech_stack}\n"
        f"**Design System:**\n"
        f"- {color_str}\n"
        f"**Completed Phases:** {completed_str}"
    )


def _build_dependency_context(project_slug: str, phase_id: str) -> str:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            return ""
        project_id = project["id"]

        phase = conn.execute(
            "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
            (project_id, phase_id),
        ).fetchone()
        if not phase:
            return ""

        deps = conn.execute(
            """SELECT p2.phase_id AS dep_phase_id, p2.name AS dep_name, p2.prompt_path
               FROM phase_dependencies pd
               JOIN phases p2 ON pd.depends_on_phase_id = p2.id
               WHERE pd.phase_id = ?""",
            (phase["id"],),
        ).fetchall()

    blocks = []
    for dep in deps:
        prompt_path = PROJECTS_DIR / project_slug / dep["prompt_path"]
        try:
            content = prompt_path.read_text(encoding="utf-8")
            blocks.append(f"## {dep['dep_name']}\n{content}")
        except FileNotFoundError:
            pass

    return "\n\n".join(blocks)


def count_full_prompt_tokens(
    project_slug: str, phase_id: str, model: str = "claude-sonnet-4-6"
) -> dict:
    context_block = _build_context_block(project_slug)
    dep_context = _build_dependency_context(project_slug, phase_id)

    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        phase = conn.execute(
            "SELECT prompt_path FROM phases WHERE project_id = ? AND phase_id = ?",
            (project["id"], phase_id),
        ).fetchone()
        if not phase:
            raise FileNotFoundError(f"Phase '{phase_id}' not found")
        prompt_path_rel = phase["prompt_path"]

    prompt_path = PROJECTS_DIR / project_slug / prompt_path_rel
    try:
        prompt_content = prompt_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        prompt_content = ""

    ctx_tokens = count_tokens(context_block, model)["token_count"]
    dep_tokens = count_tokens(dep_context, model)["token_count"]
    prompt_tokens = count_tokens(prompt_content, model)["token_count"]

    full_content = "\n\n".join(filter(None, [context_block, dep_context, prompt_content]))
    total = count_tokens(full_content, model)

    total_count = total["token_count"]

    def pct(n: int) -> float:
        return round((n / total_count * 100), 1) if total_count > 0 else 0.0

    return {
        "total": total,
        "breakdown": {
            "project_context": {
                "tokens": ctx_tokens,
                "percentage": pct(ctx_tokens),
                "description": "Project name, tech stack, design system, completed phases",
            },
            "dependency_context": {
                "tokens": dep_tokens,
                "percentage": pct(dep_tokens),
                "description": "Prompts from dependency phases",
            },
            "current_prompt": {
                "tokens": prompt_tokens,
                "percentage": pct(prompt_tokens),
                "description": "This phase's prompt content",
            },
        },
    }


def compare_models(content: str) -> list[dict]:
    results = []
    for model_id, model_info in CLAUDE_MODELS.items():
        c = count_tokens(content, model_id)
        results.append({
            "model": model_id,
            "display_name": model_info["display_name"],
            "tier": model_info["tier"],
            "token_count": c["token_count"],
            "percentage_of_limit": c["percentage_of_limit"],
            "cost_usd": c["cost_estimate_usd"],
            "cost_inr": c["cost_estimate_inr"],
            "max_input": model_info["max_input_tokens"],
            "max_output": model_info["max_output_tokens"],
            "input_price_per_mtok": model_info["input_price_per_mtok"],
        })
    return results


def get_project_token_summary(
    project_slug: str, model: str = "claude-sonnet-4-6"
) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        project_id = project["id"]

        phases = conn.execute(
            "SELECT phase_id, name, status, prompt_path FROM phases WHERE project_id = ? ORDER BY sort_order",
            (project_id,),
        ).fetchall()

        settings = conn.execute(
            "SELECT model_preference, token_budget_alert FROM project_settings WHERE project_id = ?",
            (project_id,),
        ).fetchone()

    budget = settings["token_budget_alert"] if settings else 50000
    phase_stats = []
    total_tokens = 0
    total_cost_usd = 0.0

    for phase in phases:
        prompt_path = PROJECTS_DIR / project_slug / phase["prompt_path"]
        has_content = prompt_path.exists() and prompt_path.stat().st_size > 0

        if not has_content:
            phase_stats.append({
                "phase_id": phase["phase_id"],
                "name": phase["name"],
                "status": phase["status"],
                "tokens": 0,
                "cost_usd": 0.0,
                "cost_inr": 0.0,
                "has_content": False,
            })
            continue

        try:
            full = count_full_prompt_tokens(project_slug, phase["phase_id"], model)
            t = full["total"]["token_count"]
            cost = full["total"]["cost_estimate_usd"]
        except Exception:
            t, cost = 0, 0.0

        phase_stats.append({
            "phase_id": phase["phase_id"],
            "name": phase["name"],
            "status": phase["status"],
            "tokens": t,
            "cost_usd": cost,
            "cost_inr": round(cost * USD_TO_INR, 4),
            "has_content": True,
        })
        total_tokens += t
        total_cost_usd += cost

    model_info = CLAUDE_MODELS.get(model, CLAUDE_MODELS["claude-sonnet-4-6"])
    most_expensive = max(phase_stats, key=lambda x: x["tokens"]) if phase_stats else None
    budget_pct = round((total_tokens / budget * 100), 1) if budget > 0 else 0.0

    return {
        "model": model,
        "model_display": model_info["display_name"],
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_cost_usd, 6),
        "total_cost_inr": round(total_cost_usd * USD_TO_INR, 2),
        "phase_count": len(phases),
        "phases_with_content": sum(1 for p in phase_stats if p["has_content"]),
        "phases": phase_stats,
        "most_expensive_phase": most_expensive,
        "budget": budget,
        "budget_used_percentage": budget_pct,
    }


def get_token_history(project_slug: str, phase_id: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        project_id = project["id"]

        phase = conn.execute(
            "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
            (project_id, phase_id),
        ).fetchone()
        if not phase:
            raise FileNotFoundError(f"Phase '{phase_id}' not found")

        commits = conn.execute(
            """SELECT hash, message, token_count, created_at, branch
               FROM commits
               WHERE project_id = ? AND phase_id = ?
               ORDER BY created_at ASC""",
            (project_id, phase["id"]),
        ).fetchall()

    if not commits:
        return {
            "history": [],
            "min_tokens": 0,
            "max_tokens": 0,
            "current_tokens": 0,
            "trend": "stable",
        }

    history = []
    prev_count = None
    for c in commits:
        delta = (c["token_count"] - prev_count) if prev_count is not None else 0
        history.append({
            "hash": c["hash"],
            "message": c["message"],
            "token_count": c["token_count"],
            "timestamp": c["created_at"],
            "branch": c["branch"],
            "delta": delta,
        })
        prev_count = c["token_count"]

    counts = [h["token_count"] for h in history]
    tail = counts[-5:] if len(counts) >= 5 else counts
    if len(tail) >= 2:
        trend = "increasing" if tail[-1] > tail[0] else ("decreasing" if tail[-1] < tail[0] else "stable")
    else:
        trend = "stable"

    return {
        "history": history,
        "min_tokens": min(counts),
        "max_tokens": max(counts),
        "current_tokens": counts[-1],
        "trend": trend,
    }


def check_budget(
    project_slug: str, phase_id: str, model: str = "claude-sonnet-4-6"
) -> dict:
    settings = get_project_settings(project_slug)
    budget = settings.get("token_budget_alert", 50000)

    try:
        current = count_full_prompt_tokens(project_slug, phase_id, model)
        token_count = current["total"]["token_count"]
    except Exception:
        token_count = 0

    if token_count > budget:
        status = "exceeded"
    elif token_count > budget * 0.8:
        status = "warning"
    else:
        status = "ok"

    messages = {
        "ok": f"Within budget ({round(token_count / budget * 100) if budget else 0}% used)",
        "warning": f"Approaching budget limit ({round(token_count / budget * 100) if budget else 0}% used)",
        "exceeded": f"Over budget by {token_count - budget:,} tokens!",
    }

    return {
        "status": status,
        "token_count": token_count,
        "budget": budget,
        "percentage_used": round((token_count / budget * 100), 1) if budget > 0 else 0.0,
        "remaining": budget - token_count,
        "model": model,
        "message": messages[status],
    }


def get_project_settings(project_slug: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            return {"model_preference": "claude-sonnet-4-6", "token_budget_alert": 50000}

        settings = conn.execute(
            "SELECT model_preference, token_budget_alert FROM project_settings WHERE project_id = ?",
            (project["id"],),
        ).fetchone()

    if settings:
        return {
            "model_preference": settings["model_preference"] or "claude-sonnet-4-6",
            "token_budget_alert": settings["token_budget_alert"] or 50000,
        }
    return {"model_preference": "claude-sonnet-4-6", "token_budget_alert": 50000}


def update_model_preference(project_slug: str, model: str) -> dict:
    if model not in CLAUDE_MODELS:
        raise ValueError(f"Unknown model: {model}. Valid: {list(CLAUDE_MODELS)}")

    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        project_id = project["id"]

        existing = conn.execute(
            "SELECT id FROM project_settings WHERE project_id = ?", (project_id,)
        ).fetchone()

        if existing:
            conn.execute(
                "UPDATE project_settings SET model_preference = ? WHERE project_id = ?",
                (model, project_id),
            )
        else:
            conn.execute(
                "INSERT INTO project_settings (project_id, model_preference, token_budget_alert) VALUES (?, ?, 50000)",
                (project_id, model),
            )

    return {"project": project_slug, "model_preference": model}


def get_all_project_settings() -> list[dict]:
    with get_db() as conn:
        rows = conn.execute("""
            SELECT p.slug, p.name,
                   COALESCE(ps.model_preference, 'claude-sonnet-4-6') AS model_preference,
                   COALESCE(ps.token_budget_alert, 50000) AS token_budget_alert
            FROM projects p
            LEFT JOIN project_settings ps ON ps.project_id = p.id
            ORDER BY p.name
        """).fetchall()

    results = []
    for row in rows:
        model = row["model_preference"]
        info = CLAUDE_MODELS.get(model, CLAUDE_MODELS["claude-sonnet-4-6"])
        budget = row["token_budget_alert"]
        cost_usd = round((budget / 1_000_000) * info["input_price_per_mtok"], 4)
        results.append({
            "slug": row["slug"],
            "name": row["name"],
            "model_preference": model,
            "token_budget_alert": budget,
            "cost_per_run_usd": cost_usd,
            "cost_per_run_inr": round(cost_usd * USD_TO_INR, 2),
        })
    return results


def update_budget_alert(project_slug: str, budget: int) -> dict:
    if budget < 1000:
        raise ValueError("Budget must be at least 1,000 tokens")

    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")
        project_id = project["id"]

        existing = conn.execute(
            "SELECT id FROM project_settings WHERE project_id = ?", (project_id,)
        ).fetchone()

        if existing:
            conn.execute(
                "UPDATE project_settings SET token_budget_alert = ? WHERE project_id = ?",
                (budget, project_id),
            )
        else:
            conn.execute(
                "INSERT INTO project_settings (project_id, model_preference, token_budget_alert) VALUES (?, 'claude-sonnet-4-6', ?)",
                (project_id, budget),
            )

    return {"project": project_slug, "token_budget_alert": budget}


def generate_optimization_tips(summary: dict) -> list[dict]:
    tips = []
    model = summary.get("model", "claude-sonnet-4-6")
    cheapest_model = min(CLAUDE_MODELS, key=lambda m: CLAUDE_MODELS[m]["input_price_per_mtok"])
    cheapest_info = CLAUDE_MODELS[cheapest_model]
    current_info = CLAUDE_MODELS.get(model, CLAUDE_MODELS["claude-sonnet-4-6"])

    if model != cheapest_model and summary["total_cost_usd"] > 0:
        savings_usd = summary["total_cost_usd"] * (
            1 - cheapest_info["input_price_per_mtok"] / current_info["input_price_per_mtok"]
        )
        savings_inr = round(savings_usd * USD_TO_INR, 2)
        pct_saved = round(
            (1 - cheapest_info["input_price_per_mtok"] / current_info["input_price_per_mtok"]) * 100
        )
        tips.append({
            "icon": "💡",
            "text": (
                f"Switching to {cheapest_info['display_name']} could save "
                f"₹{savings_inr} ({pct_saved}% cheaper than {current_info['display_name']}) "
                f"across all phases."
            ),
        })

    expensive = [p for p in summary.get("phases", []) if p["tokens"] > 0]
    if expensive:
        most_exp = max(expensive, key=lambda x: x["tokens"])
        if summary["total_tokens"] > 0:
            phase_pct = round(most_exp["tokens"] / summary["total_tokens"] * 100)
            if phase_pct > 35:
                tips.append({
                    "icon": "💡",
                    "text": (
                        f"Phase \"{most_exp['name']}\" uses {phase_pct}% of all project tokens "
                        f"({most_exp['tokens']:,} tk). Consider condensing its prompt or dependencies."
                    ),
                })

    if summary["budget_used_percentage"] > 80:
        tips.append({
            "icon": "⚠️",
            "text": (
                f"Total token usage is at {summary['budget_used_percentage']}% of your project budget. "
                f"Consider raising the budget or trimming phase prompts."
            ),
        })

    return tips
