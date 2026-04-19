from typing import Optional

from server.services.project_service import get_project
from server.services.prompt_service import parse_sections

# ── Keywords for phase detection ──────────────────────────────────────────────

_SCREEN_KEYWORDS = [
    "home", "dashboard", "detail", "profile", "settings", "onboarding",
    "splash", "feed", "search", "explore", "map", "calendar", "timeline",
    "history", "favorites", "checkout", "cart", "inbox", "leaderboard",
]

# Generic terms that indicate screens exist but shouldn't become screen names
_SCREEN_GENERIC = {"screen", "view", "page", "list", "notification", "chat"}

_FEATURE_KEYWORDS = [
    "auth", "login", "signup", "register", "authentication", "social",
    "notification", "push", "analytics", "tracking", "offline", "sync",
    "payment", "billing", "subscription", "export", "import", "share",
    "camera", "gallery", "photo", "video", "audio", "location", "map",
    "timer", "reminder", "alarm", "widget", "shortcut",
]

_DATA_KEYWORDS = [
    "database", "storage", "model", "room", "sqlite", "local", "persist",
    "cache", "data", "repository", "entity", "dao",
]

_API_KEYWORDS = [
    "api", "rest", "http", "backend", "server", "endpoint", "firebase",
    "supabase", "graphql", "retrofit", "ktor", "network", "remote",
]

# ── Template content for phases ───────────────────────────────────────────────

def _architecture_content(phase_name: str, phase_id: str, project) -> str:
    stack = ", ".join(project.tech_stack) if project.tech_stack else "Unknown"
    return f"""# {phase_name}

## Context
Project: {project.project_name}
Description: {project.description}
Tech Stack: {stack}
Phase: {phase_id} — Foundation setup

## UI Details
- Primary: #6200EE
- Background: #121212
- Surface: #1E1E1E
- On Primary: #FFFFFF
- On Background: #FFFFFF
- Accent: #03DAC6

## Features
1. Initialize project with {stack}
2. Set up folder structure following clean architecture
3. Configure build system and dependencies
4. Set up dependency injection framework
5. Create base classes / interfaces for repositories
6. Configure navigation component

## Logic
- Follow MVVM architecture pattern
- Separate concerns: data / domain / presentation layers
- Create base ViewModel with error handling
- Set up coroutines / async handling

## Constraints
- All code in {stack}
- Follow official style guides
- No hardcoded strings — use string resources
- All colors defined as theme attributes

## Expected Output
- Project structure with all modules
- Working empty app that compiles and runs
- Agent confirmation: "{phase_id} code complete"
"""


def _data_layer_content(phase_name: str, phase_id: str, project) -> str:
    stack = ", ".join(project.tech_stack) if project.tech_stack else "Unknown"
    return f"""# {phase_name}

## Context
Project: {project.project_name}
Description: {project.description}
Tech Stack: {stack}
Phase: {phase_id} — Data models and local persistence

## UI Details
(Data layer — no UI components)

## Features
1. Define all data entities / models
2. Create local database schema (Room / SQLite)
3. Implement repository pattern
4. Create DAOs with CRUD operations
5. Set up database migrations
6. Add data validation

## Logic
- Entities represent core business objects
- Repository abstracts data source from domain
- DAOs are the only database access point
- Use Flow / LiveData for reactive data

## Constraints
- All database operations off main thread
- Entities should be simple data classes
- No business logic in repositories

## Expected Output
- All entity classes
- Database class with all tables
- Repository implementations
- Working CRUD operations
- Agent confirmation: "{phase_id} code complete"
"""


def _screen_content(phase_name: str, phase_id: str, project, description: str) -> str:
    stack = ", ".join(project.tech_stack) if project.tech_stack else "Unknown"
    colors = project.design_system.colors
    primary = colors.get("primary", "#6200EE")
    bg = colors.get("background", "#121212")
    surface = colors.get("surface", "#1E1E1E")
    accent = colors.get("accent", "#03DAC6")
    return f"""# {phase_name}

## Context
Project: {project.project_name}
Description: {project.description}
Tech Stack: {stack}
Phase: {phase_id} — {description or phase_name}

## UI Details
- Primary: {primary}
- Background: {bg}
- Surface: {surface}
- Accent: {accent}
- On Primary: #FFFFFF
- On Background: #FFFFFF
- On Surface: #E0E0E0
- Typography: Title 24sp Bold, Body 16sp Regular, Caption 12sp

## Features
1. {phase_name} layout with proper Material Design components
2. Loading state with shimmer or progress indicator
3. Empty state with descriptive message and action button
4. Error state with retry option
5. Proper navigation integration
6. Responsive to different screen sizes

## Logic
- ViewModel exposes UI state via StateFlow
- Single source of truth for screen data
- Handle configuration changes gracefully
- Debounce user input where applicable

## Constraints
- Minimum touch target: 48dp
- All strings in strings.xml
- Support both light and dark theme
- Accessible: content descriptions on all icons

## Expected Output
- {phase_name} composable / XML layout
- ViewModel with state management
- Navigation entry and arguments
- Agent confirmation: "{phase_id} code complete"
"""


def _feature_content(phase_name: str, phase_id: str, project, description: str) -> str:
    stack = ", ".join(project.tech_stack) if project.tech_stack else "Unknown"
    return f"""# {phase_name}

## Context
Project: {project.project_name}
Description: {project.description}
Tech Stack: {stack}
Phase: {phase_id} — {description or phase_name}

## UI Details
- Follow established design system from earlier phases
- Primary: {project.design_system.colors.get("primary", "#6200EE")}
- Accent: {project.design_system.colors.get("accent", "#03DAC6")}

## Features
1. Core {phase_name} functionality
2. Error handling for all failure scenarios
3. Loading states during async operations
4. User feedback (toasts, snackbars, dialogs)
5. Integration with existing data layer

## Logic
- Business logic in use cases / interactors
- Repository handles data operations
- ViewModel coordinates UI ↔ domain

## Constraints
- All network calls on IO dispatcher
- Validate all user inputs before processing
- Handle no-internet gracefully

## Expected Output
- Feature implementation
- Unit tests for business logic
- Integration with existing screens
- Agent confirmation: "{phase_id} code complete"
"""


def _api_content(phase_name: str, phase_id: str, project, description: str) -> str:
    stack = ", ".join(project.tech_stack) if project.tech_stack else "Unknown"
    return f"""# {phase_name}

## Context
Project: {project.project_name}
Description: {project.description}
Tech Stack: {stack}
Phase: {phase_id} — {description or phase_name}

## UI Details
(API integration — no direct UI, affects existing screens)

## Features
1. API client setup with base URL and headers
2. Authentication token management
3. All required API endpoints implementation
4. Response parsing and error mapping
5. Retry logic with exponential backoff
6. Offline caching strategy

## Logic
- Remote data source implements repository interface
- Map API responses to domain models
- Handle HTTP errors and network exceptions
- Cache responses locally when appropriate

## Constraints
- Never hardcode API keys — use environment/BuildConfig
- All API calls through repository
- Handle 401 → refresh token → retry

## Expected Output
- API client configuration
- All endpoint implementations
- Error handling for network issues
- Agent confirmation: "{phase_id} code complete"
"""


# ── Phase plan generation ─────────────────────────────────────────────────────

def _extract_screens(description: str) -> list[str]:
    desc_lower = description.lower()
    found = []
    for kw in _SCREEN_KEYWORDS:
        if kw in desc_lower:
            found.append(kw)
    return list(dict.fromkeys(found))  # deduplicate, preserve order


def _extract_features(description: str) -> list[str]:
    desc_lower = description.lower()
    found = []
    for kw in _FEATURE_KEYWORDS:
        if kw in desc_lower:
            found.append(kw)
    return list(dict.fromkeys(found))


def _has_data_layer(description: str) -> bool:
    desc_lower = description.lower()
    return any(kw in desc_lower for kw in _DATA_KEYWORDS)


def _has_api(description: str) -> bool:
    desc_lower = description.lower()
    return any(kw in desc_lower for kw in _API_KEYWORDS)


def _target_phase_count(complexity: str) -> int:
    return {"simple": 5, "medium": 8, "complex": 12}.get(complexity, 8)


def generate_project_plan(
    slug: str,
    app_description: str,
    target_platform: str = "android",
    complexity: str = "medium",
) -> dict:
    target = _target_phase_count(complexity)
    screens = _extract_screens(app_description)
    features = _extract_features(app_description)
    has_data = _has_data_layer(app_description)
    has_api = _has_api(app_description)

    phases = []

    # Phase 1: Architecture (always)
    phases.append({
        "name": "Base Architecture",
        "description": f"Project setup and architecture for {target_platform}",
        "depends_on": [],
        "template": "architecture",
    })

    # Phase 2: Data layer (if needed)
    if has_data or complexity != "simple":
        phases.append({
            "name": "Data Layer",
            "description": "Entities, database, repositories",
            "depends_on": ["phase_01"],
            "template": "feature",
        })
        data_dep = "phase_02"
    else:
        data_dep = "phase_01"

    current_phase = len(phases) + 1

    # Core screens (deduplicated, capped by target)
    screen_budget = max(2, target - len(phases) - (1 if has_api else 0) - 2)
    added_screens = set()

    # Always add a home/main screen
    home_names = ["home", "dashboard", "main", "feed", "list"]
    home_screen = next((s for s in screens if s in home_names), None)
    if home_screen or True:  # always add home
        name = (home_screen or "home").title() + " Screen"
        if name not in added_screens:
            phases.append({
                "name": name,
                "description": f"Main {home_screen or 'home'} screen",
                "depends_on": [f"phase_{current_phase - 1:02d}"],
                "template": "screen",
            })
            added_screens.add(name)
            current_phase += 1

    # Auth if mentioned
    if any(kw in features for kw in ["auth", "login", "signup", "register", "authentication"]):
        if len(phases) < target - 2:
            phases.append({
                "name": "Authentication",
                "description": "Login, signup, and session management",
                "depends_on": [data_dep],
                "template": "feature",
            })
            current_phase += 1

    # Additional screens (up to budget)
    secondary_screens = [s for s in screens if s not in home_names and s not in ["auth", "login"]]
    for screen in secondary_screens[:screen_budget - 1]:
        name = screen.title() + " Screen"
        if name not in added_screens and len(phases) < target - 2:
            phases.append({
                "name": name,
                "description": f"{screen.title()} screen",
                "depends_on": [f"phase_{len(phases):02d}"],
                "template": "screen",
            })
            added_screens.add(name)
            current_phase += 1

    # API integration if needed
    if has_api and len(phases) < target - 1:
        phases.append({
            "name": "API Integration",
            "description": "Remote data sources and network layer",
            "depends_on": [data_dep],
            "template": "api",
        })
        current_phase += 1

    # Non-screen features
    skip_features = {"auth", "login", "signup", "register", "authentication"}
    for feat in features:
        if feat not in skip_features and len(phases) < target - 1:
            name = feat.replace("_", " ").title()
            phases.append({
                "name": name,
                "description": f"{name} feature implementation",
                "depends_on": [f"phase_{len(phases):02d}"],
                "template": "feature",
            })
            current_phase += 1

    # Final: Settings screen for medium/complex
    if complexity != "simple" and len(phases) < target:
        phase_ids = [f"phase_{i+1:02d}" for i in range(len(phases))]
        phases.append({
            "name": "Settings & Polish",
            "description": "Settings screen, final polish, and accessibility",
            "depends_on": phase_ids[-2:] if len(phase_ids) >= 2 else phase_ids,
            "template": "screen",
        })

    strategy_lines = [
        f"Build {slug} in {len(phases)} phases following dependency order.",
        "Start with Base Architecture, then Data Layer before any screens.",
        f"Platform: {target_platform}, Complexity: {complexity}.",
        "Each phase must be completed before dependent phases unlock.",
    ]

    return {
        "phases": phases,
        "strategy": " ".join(strategy_lines),
    }


# ── Phase prompt generation ───────────────────────────────────────────────────

def _detect_template_type(phase_name: str, description: str) -> str:
    name_lower = phase_name.lower()
    desc_lower = (description or "").lower()
    combined = name_lower + " " + desc_lower

    if any(kw in combined for kw in ["architecture", "setup", "structure", "base", "foundation"]):
        return "architecture"
    if any(kw in combined for kw in ["screen", "view", "page", "ui", "layout", "compose"]):
        return "screen"
    if any(kw in combined for kw in ["api", "network", "remote", "http", "retrofit", "ktor"]):
        return "api"
    return "feature"


def generate_phase_prompt(
    slug: str,
    phase_id: str,
    additional_details: Optional[str] = None,
    ui_style: Optional[str] = None,
) -> dict:
    project = get_project(slug)
    phase = next((p for p in project.phases if p.id == phase_id), None)
    if not phase:
        raise FileNotFoundError(f"Phase '{phase_id}' not found in project '{slug}'")

    template_type = _detect_template_type(phase.name, phase.description)
    desc = phase.description or phase.name
    if additional_details:
        desc += f". {additional_details}"

    if template_type == "architecture":
        content = _architecture_content(phase.name, phase_id, project)
    elif template_type == "screen":
        content = _screen_content(phase.name, phase_id, project, desc)
    elif template_type == "api":
        content = _api_content(phase.name, phase_id, project, desc)
    else:
        content = _feature_content(phase.name, phase_id, project, desc)

    if ui_style:
        content = content.replace(
            "## UI Details",
            f"## UI Details\n- Style: {ui_style}",
            1,
        )

    # Add context from completed dependency phases
    completed_deps = []
    for dep_id in phase.depends_on:
        dep_phase = next((p for p in project.phases if p.id == dep_id), None)
        if dep_phase and dep_phase.status == "completed":
            completed_deps.append(f"- {dep_phase.name} ({dep_id}): COMPLETED")

    if completed_deps:
        dep_block = "\n## Dependencies Completed\n" + "\n".join(completed_deps) + "\n"
        content = content.replace("## UI Details", dep_block + "\n## UI Details", 1)

    sections = parse_sections(content)
    return {
        "prompt": content,
        "section_count": len(sections),
        "sections": [s["title"] for s in sections],
        "template_type": template_type,
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

def sort_by_dependencies(phases: list) -> list:
    """Topological sort of phases by depends_on."""
    phase_map = {p.id: p for p in phases}
    visited = set()
    result = []

    def visit(phase_id: str):
        if phase_id in visited:
            return
        visited.add(phase_id)
        ph = phase_map.get(phase_id)
        if ph:
            for dep in ph.depends_on:
                visit(dep)
            result.append(ph)

    for phase in phases:
        visit(phase.id)

    return result


def parse_color_string(colors_str: str) -> dict:
    """Parse 'primary:#HEX, bg:#HEX' into dict."""
    result = {}
    if not colors_str:
        return result
    for pair in colors_str.split(","):
        pair = pair.strip()
        if ":" in pair:
            k, v = pair.split(":", 1)
            result[k.strip()] = v.strip()
    return result
