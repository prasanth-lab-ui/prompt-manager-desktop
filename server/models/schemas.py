from pydantic import BaseModel, Field
from typing import Optional


class ProjectCreate(BaseModel):
    name: str
    description: str
    tech_stack: list[str] = Field(default_factory=list)


class DesignSystem(BaseModel):
    colors: dict[str, str] = Field(default_factory=dict)
    icons: dict[str, dict] = Field(default_factory=dict)


class PhaseCreate(BaseModel):
    name: str
    description: str
    depends_on: list[str] = Field(default_factory=list)


class Phase(BaseModel):
    id: str
    name: str
    description: str
    status: str  # "locked" | "in_progress" | "completed"
    depends_on: list[str] = Field(default_factory=list)
    prompt_path: str
    token_estimate: Optional[int] = None
    completion_marker: Optional[str] = None


class MainGraph(BaseModel):
    project_name: str
    description: str
    tech_stack: list[str] = Field(default_factory=list)
    design_system: DesignSystem = Field(default_factory=DesignSystem)
    phases: list[Phase] = Field(default_factory=list)


class ProjectMeta(BaseModel):
    model_config = {"protected_namespaces": ()}

    created_at: str
    updated_at: str
    model_preference: str = "claude-sonnet-4-6"
    change_thresholds: dict = Field(default_factory=dict)


class ProjectSummary(BaseModel):
    slug: str
    name: str
    description: str
    phase_count: int
    completed_phases: int
    created_at: str
    updated_at: str
