import re
import json
from typing import Optional

import httpx

from server.database.db import get_db
from server.services.token_service import count_tokens, CLAUDE_MODELS, USD_TO_INR
from server.services.prompt_service import get_prompt, parse_sections, _find_phase, _write_text
from server.services.version_service import create_commit

CLAUDE_API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-4-6"

# ── System prompts ────────────────────────────────────────────────────────────

ENHANCE_SYSTEM_PROMPT = """You are an expert prompt engineer who improves prompts for AI coding agents (like Claude Code). Your job is to ENHANCE a prompt by adding missing details that would help the agent produce better code.

You must:
1. Keep ALL existing content — do not remove or rephrase anything the user wrote
2. ADD missing details in these categories (only what's actually missing):
   - Error handling: what happens when things go wrong
   - Edge cases: boundary conditions, empty states, null values
   - Accessibility: screen reader support, contrast ratios, touch targets
   - Loading/empty/error states if not specified
   - Data validation: input validation rules
   - Animation details if UI mentions transitions
3. Mark your additions clearly by wrapping them in HTML comments:
   <!-- ENHANCED: reason -->
   Your addition here
   <!-- /ENHANCED -->
4. Preserve the exact markdown structure (## headings, formatting)
5. Do NOT change UI colors, layout, or design decisions
6. Do NOT add speculative features the user did not mention

Output ONLY the complete enhanced prompt. No explanations before or after."""

OPTIMIZE_SYSTEM_PROMPT = """You are an expert prompt engineer who optimizes prompts for AI coding agents to minimize token usage WITHOUT losing any meaning or instructions.

You must:
1. PRESERVE all technical requirements — nothing functional can be removed
2. PRESERVE all UI specifications (colors, icons, layouts, hex codes)
3. PRESERVE all business logic and constraints
4. Apply these optimization techniques:
   - Remove redundant/repeated information
   - Consolidate similar instructions into concise lists
   - Replace verbose descriptions with precise, terse language
   - Remove filler words and unnecessary adjectives
   - Merge overlapping sections
   - Convert verbose paragraphs into concise bullet points
5. The optimized prompt MUST be functionally identical — an agent should produce the SAME code from both versions

First line of output must be: <!-- TOKEN_REDUCTION: estimated_percentage -->
Then the complete optimized prompt.
No explanations before or after."""

DETAIL_UI_SYSTEM_PROMPT = """You are an expert UI/UX designer who expands vague UI descriptions into precise, implementation-ready specifications for coding agents.

You must:
1. KEEP all existing UI details exactly as written
2. EXPAND the ## UI Details section (or create one if missing) with:
   - Complete color palette with hex codes
   - Typography: font sizes and weights for each text level
   - Spacing: margins and padding values for each component
   - Border radius values
   - Icon names with sizes and colors
   - Touch target sizes (minimum 48dp)
3. ADD or expand these subsections if missing:
   ### Component States
   - Default, hover/pressed, focused, disabled states with colors
   ### Animations & Transitions
   - Duration, easing, what animates
4. Wrap all additions in:
   <!-- UI_DETAIL: what was added -->
   Content
   <!-- /UI_DETAIL -->
5. Output ONLY the complete prompt with expanded UI. No explanations."""


# ── Claude API call ───────────────────────────────────────────────────────────

def _call_claude(api_key: str, system_prompt: str, user_message: str,
                 model: str = DEFAULT_MODEL, max_tokens: int = 8192) -> tuple[str, int, int]:
    """Returns (text, input_tokens, output_tokens)."""
    if not api_key or not api_key.strip():
        raise ValueError("API key is required. Please enter your Claude API key.")

    response = httpx.post(
        CLAUDE_API_URL,
        headers={
            "x-api-key": api_key.strip(),
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": model,
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_message}],
        },
        timeout=120.0,
    )

    if response.status_code == 401:
        raise ValueError("Invalid API key. Please check and try again.")
    if response.status_code == 429:
        raise ValueError("Rate limited. Please wait a moment and try again.")
    if response.status_code != 200:
        err = response.json().get("error", {})
        raise RuntimeError(f"Claude API error: {err.get('message', response.text)}")

    data = response.json()
    text = data["content"][0]["text"]
    usage = data.get("usage", {})
    return text, usage.get("input_tokens", 0), usage.get("output_tokens", 0)


# ── Cost tracking ─────────────────────────────────────────────────────────────

def _track_review_cost(project_slug: str, phase_db_id: Optional[int], action: str,
                        input_tokens: int, output_tokens: int, model: str,
                        token_delta: Optional[int] = None) -> dict:
    model_info = CLAUDE_MODELS.get(model, CLAUDE_MODELS[DEFAULT_MODEL])
    input_cost = (input_tokens / 1_000_000) * model_info["input_price_per_mtok"]
    output_cost = (output_tokens / 1_000_000) * model_info["output_price_per_mtok"]
    total_cost = input_cost + output_cost

    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            raise FileNotFoundError(f"Project '{project_slug}' not found")

        row = conn.execute(
            """INSERT INTO review_history
               (project_id, phase_id, action, input_tokens, output_tokens, model, cost_usd, token_delta)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (project["id"], phase_db_id, action, input_tokens, output_tokens,
             model, total_cost, token_delta),
        )
        review_id = row.lastrowid

    return {
        "review_id": review_id,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": round(total_cost, 6),
        "cost_inr": round(total_cost * USD_TO_INR, 4),
    }


# ── Section diff ──────────────────────────────────────────────────────────────

def generate_section_diff(original: str, improved: str) -> list[dict]:
    """Section-by-section comparison for cherry-picking."""
    original_sections = parse_sections(original)
    improved_sections = parse_sections(improved)

    orig_map = {s["title"]: s for s in original_sections}
    imp_map = {s["title"]: s for s in improved_sections}

    all_titles = list(dict.fromkeys(
        [s["title"] for s in original_sections] +
        [s["title"] for s in improved_sections]
    ))

    result = []
    for title in all_titles:
        orig = orig_map.get(title)
        imp = imp_map.get(title)

        if orig and imp:
            changed = orig["content"].strip() != imp["content"].strip()
            result.append({
                "title": title,
                "status": "modified" if changed else "unchanged",
                "original_content": orig["content"].strip(),
                "improved_content": imp["content"].strip(),
            })
        elif imp and not orig:
            result.append({
                "title": title,
                "status": "added",
                "original_content": None,
                "improved_content": imp["content"].strip(),
            })
        elif orig and not imp:
            result.append({
                "title": title,
                "status": "removed",
                "original_content": orig["content"].strip(),
                "improved_content": None,
            })

    return result


def apply_section_selections(original: str, improved: str,
                              selections: dict) -> str:
    """Build final prompt by cherry-picking sections."""
    orig_sections = parse_sections(original)
    imp_sections = parse_sections(improved)

    orig_map = {s["title"]: s for s in orig_sections}
    imp_map = {s["title"]: s for s in imp_sections}

    # Preserve section order from improved (may have added sections in logical positions)
    all_titles = list(dict.fromkeys(
        [s["title"] for s in imp_sections] +
        [s["title"] for s in orig_sections]
    ))

    # Find preamble (content before first ## header) from original
    preamble = ""
    first_header_pos = original.find("\n## ")
    if first_header_pos == -1:
        first_header_pos = original.find("## ")
        if first_header_pos > 0:
            preamble = original[:first_header_pos].rstrip()
    elif first_header_pos > 0:
        preamble = original[:first_header_pos].rstrip()

    result_parts = [preamble] if preamble else []

    for title in all_titles:
        use_improved = selections.get(title, False)
        if use_improved and title in imp_map:
            result_parts.append(f"## {title}\n{imp_map[title]['content'].strip()}")
        elif title in orig_map:
            result_parts.append(f"## {title}\n{orig_map[title]['content'].strip()}")
        # New section not accepted → skip

    return "\n\n".join(result_parts).strip() + "\n"


# ── Enhancement parsing ───────────────────────────────────────────────────────

def _parse_enhancements(content: str) -> list[dict]:
    pattern = r"<!-- ENHANCED: (.*?) -->\n(.*?)<!-- /ENHANCED -->"
    matches = re.findall(pattern, content, re.DOTALL)
    return [{"reason": m[0].strip(), "content": m[1].strip()} for m in matches]


def _parse_ui_details_added(content: str) -> list[dict]:
    pattern = r"<!-- UI_DETAIL: (.*?) -->\n(.*?)<!-- /UI_DETAIL -->"
    matches = re.findall(pattern, content, re.DOTALL)
    return [{"description": m[0].strip(), "content": m[1].strip()} for m in matches]


def _extract_new_colors(original: str, detailed: str) -> list[dict]:
    original_colors = set(c.lower() for c in re.findall(r"#[0-9A-Fa-f]{3,8}", original))
    detailed_colors = re.findall(r"#[0-9A-Fa-f]{3,8}", detailed)
    seen = set()
    result = []
    for c in detailed_colors:
        lc = c.lower()
        if lc not in original_colors and lc not in seen:
            seen.add(lc)
            context = next(
                (line.strip() for line in detailed.split("\n") if lc in line.lower()),
                ""
            )
            result.append({"hex": c, "context": context})
    return result


def _strip_markers(content: str) -> str:
    """Remove <!-- ENHANCED: ... --> and <!-- UI_DETAIL: ... --> wrapper comments."""
    content = re.sub(r"<!-- ENHANCED: .*? -->\n", "", content)
    content = re.sub(r"<!-- /ENHANCED -->\n?", "", content)
    content = re.sub(r"<!-- UI_DETAIL: .*? -->\n", "", content)
    content = re.sub(r"<!-- /UI_DETAIL -->\n?", "", content)
    return content


# ── Phase 7 public actions ────────────────────────────────────────────────────

def enhance_prompt(project_slug: str, phase_id: str, api_key: str,
                   instructions: Optional[str] = None) -> dict:
    phase_data, _ = _find_phase(project_slug, phase_id)
    phase_db_id = phase_data["id"]
    prompt_data = get_prompt(project_slug, phase_id)
    original = prompt_data["raw"]

    with get_db() as conn:
        project = conn.execute(
            "SELECT name, tech_stack FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
    tech_stack = json.loads(project["tech_stack"] or "[]")
    context = f"Project: {project['name']}\nTech Stack: {', '.join(tech_stack)}"

    user_message = f"Project context:\n{context}\n\nPrompt to enhance:\n\n---\n{original}\n---"
    if instructions:
        user_message += f"\n\nAdditional focus: {instructions}"

    improved, in_tok, out_tok = _call_claude(api_key, ENHANCE_SYSTEM_PROMPT, user_message)

    original_tokens = count_tokens(original)["token_count"]
    improved_tokens = count_tokens(improved)["token_count"]
    token_delta = improved_tokens - original_tokens

    cost = _track_review_cost(project_slug, phase_db_id, "enhance",
                               in_tok, out_tok, DEFAULT_MODEL, token_delta)

    return {
        "review_id": cost["review_id"],
        "action": "enhance",
        "original": original,
        "enhanced": improved,
        "diff": generate_section_diff(original, improved),
        "enhancements": _parse_enhancements(improved),
        "cost": cost,
        "original_tokens": original_tokens,
        "enhanced_tokens": improved_tokens,
        "token_delta": token_delta,
    }


def optimize_prompt(project_slug: str, phase_id: str, api_key: str,
                    target_reduction: Optional[int] = None,
                    instructions: Optional[str] = None) -> dict:
    phase_data, _ = _find_phase(project_slug, phase_id)
    phase_db_id = phase_data["id"]
    prompt_data = get_prompt(project_slug, phase_id)
    original = prompt_data["raw"]
    original_tokens = count_tokens(original)["token_count"]

    user_message = (
        f"Prompt to optimize:\n\n---\n{original}\n---\n\nCurrent token count: {original_tokens}"
    )
    if target_reduction:
        user_message += f"\nTarget: reduce by at least {target_reduction}%."
    if instructions:
        user_message += f"\nAdditional instructions: {instructions}"

    raw_output, in_tok, out_tok = _call_claude(api_key, OPTIMIZE_SYSTEM_PROMPT, user_message)

    # Strip TOKEN_REDUCTION comment from first line
    lines = raw_output.split("\n")
    if lines and "TOKEN_REDUCTION" in lines[0]:
        optimized = "\n".join(lines[1:]).strip()
    else:
        optimized = raw_output.strip()

    optimized_tokens = count_tokens(optimized)["token_count"]
    tokens_saved = original_tokens - optimized_tokens
    reduction_pct = round((tokens_saved / original_tokens) * 100, 1) if original_tokens > 0 else 0

    model_info = CLAUDE_MODELS[DEFAULT_MODEL]
    savings_per_use_usd = (tokens_saved / 1_000_000) * model_info["input_price_per_mtok"]
    uses_to_break_even = (
        round(((in_tok + out_tok) / 1_000_000) *
              ((model_info["input_price_per_mtok"] + model_info["output_price_per_mtok"]) / 2)
              / savings_per_use_usd)
        if savings_per_use_usd > 0 else None
    )

    cost = _track_review_cost(project_slug, phase_db_id, "optimize",
                               in_tok, out_tok, DEFAULT_MODEL, -tokens_saved)

    return {
        "review_id": cost["review_id"],
        "action": "optimize",
        "original": original,
        "optimized": optimized,
        "diff": generate_section_diff(original, optimized),
        "cost": cost,
        "original_tokens": original_tokens,
        "optimized_tokens": optimized_tokens,
        "tokens_saved": tokens_saved,
        "reduction_percentage": reduction_pct,
        "savings_per_use_usd": round(savings_per_use_usd, 6),
        "savings_per_use_inr": round(savings_per_use_usd * USD_TO_INR, 4),
        "uses_to_break_even": uses_to_break_even,
    }


def detail_ui_prompt(project_slug: str, phase_id: str, api_key: str,
                     design_framework: Optional[str] = None,
                     instructions: Optional[str] = None) -> dict:
    phase_data, _ = _find_phase(project_slug, phase_id)
    phase_db_id = phase_data["id"]
    prompt_data = get_prompt(project_slug, phase_id)
    original = prompt_data["raw"]

    with get_db() as conn:
        project = conn.execute(
            "SELECT name, tech_stack, design_system FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
    tech_stack = json.loads(project["tech_stack"] or "[]")
    design_system = project["design_system"] or "{}"
    platform = design_framework or (tech_stack[0] if tech_stack else "Unknown")

    user_message = (
        f"Project design system:\n{design_system}\n\nPlatform/Framework: {platform}\n\n"
        f"Prompt to detail:\n\n---\n{original}\n---"
    )
    if instructions:
        user_message += f"\n\nFocus on: {instructions}"

    improved, in_tok, out_tok = _call_claude(api_key, DETAIL_UI_SYSTEM_PROMPT, user_message)

    original_tokens = count_tokens(original)["token_count"]
    improved_tokens = count_tokens(improved)["token_count"]
    token_delta = improved_tokens - original_tokens

    cost = _track_review_cost(project_slug, phase_db_id, "detail_ui",
                               in_tok, out_tok, DEFAULT_MODEL, token_delta)

    return {
        "review_id": cost["review_id"],
        "action": "detail_ui",
        "original": original,
        "detailed": improved,
        "diff": generate_section_diff(original, improved),
        "ui_additions": _parse_ui_details_added(improved),
        "new_colors": _extract_new_colors(original, improved),
        "cost": cost,
        "original_tokens": original_tokens,
        "detailed_tokens": improved_tokens,
        "token_delta": token_delta,
    }


# ── Apply review ──────────────────────────────────────────────────────────────

def apply_review(project_slug: str, phase_id: str, action: str, mode: str,
                 improved_content: Optional[str] = None,
                 original_content: Optional[str] = None,
                 selections: Optional[dict] = None,
                 commit_message: Optional[str] = None,
                 review_id: Optional[int] = None) -> dict:
    """Apply accepted review changes: save to file and create commit."""
    if mode == "reject":
        if review_id:
            with get_db() as conn:
                conn.execute(
                    "UPDATE review_history SET accepted = 0 WHERE id = ?", (review_id,)
                )
        return {"accepted": False}

    if not improved_content:
        raise ValueError("improved_content is required for accept modes")

    # Build final content
    if mode == "accept_all":
        final_content = _strip_markers(improved_content)
    elif mode == "accept_sections":
        if not original_content or selections is None:
            raise ValueError("original_content and selections required for accept_sections")
        merged = apply_section_selections(original_content, improved_content, selections)
        final_content = _strip_markers(merged)
    else:
        raise ValueError(f"Unknown mode: {mode}")

    # Save and commit
    action_labels = {"enhance": "AI Enhancement", "optimize": "AI Optimization", "detail_ui": "AI UI Detail"}
    default_msg = commit_message or action_labels.get(action, "AI Review applied")
    commit = create_commit(project_slug, phase_id, final_content, message=default_msg)

    # Write to prompt.md
    phase_data, prompt_path = _find_phase(project_slug, phase_id)
    _write_text(prompt_path, final_content)

    # Mark accepted in history
    if review_id:
        with get_db() as conn:
            conn.execute(
                "UPDATE review_history SET accepted = 1 WHERE id = ?", (review_id,)
            )

    return {"accepted": True, "commit": commit}


# ── Review history ────────────────────────────────────────────────────────────

def get_review_history(project_slug: str, phase_id: Optional[str] = None) -> list[dict]:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            return []

        if phase_id:
            phase = conn.execute(
                "SELECT id FROM phases WHERE project_id = ? AND phase_id = ?",
                (project["id"], phase_id),
            ).fetchone()
            phase_db_id = phase["id"] if phase else None
            rows = conn.execute(
                """SELECT r.*, p.phase_id as phase_label FROM review_history r
                   LEFT JOIN phases p ON r.phase_id = p.id
                   WHERE r.project_id = ? AND r.phase_id = ?
                   ORDER BY r.created_at DESC LIMIT 20""",
                (project["id"], phase_db_id),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT r.*, p.phase_id as phase_label FROM review_history r
                   LEFT JOIN phases p ON r.phase_id = p.id
                   WHERE r.project_id = ?
                   ORDER BY r.created_at DESC LIMIT 50""",
                (project["id"],),
            ).fetchall()

    return [dict(r) for r in rows]


def get_cost_summary(project_slug: str) -> dict:
    with get_db() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE slug = ?", (project_slug,)
        ).fetchone()
        if not project:
            return {"total_cost_usd": 0, "total_cost_inr": 0, "review_count": 0}

        row = conn.execute(
            """SELECT COUNT(*) as cnt, COALESCE(SUM(cost_usd), 0) as total
               FROM review_history WHERE project_id = ?""",
            (project["id"],),
        ).fetchone()

    total_usd = row["total"]
    return {
        "total_cost_usd": round(total_usd, 6),
        "total_cost_inr": round(total_usd * USD_TO_INR, 4),
        "review_count": row["cnt"],
    }
