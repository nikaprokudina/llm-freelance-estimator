from pydantic import BaseModel
from typing import Optional, TypedDict


class Task(BaseModel):
    name: str
    description: str
    days: int
    cost_rub: int


class AnalysisResult(BaseModel):
    project_type: str = ""
    requirements: list[str] = []
    constraints: dict = {}
    grey_zones: list[str] = []
    contradictions: list[str] = []
    has_enough_data: bool = True


class GenerationResult(BaseModel):
    wbs: list[Task] = []
    total_days: int = 0
    total_cost_rub: int = 0
    risks: list[str] = []
    proposal_md: str = ""


class AgentOutput(BaseModel):
    state: str
    questions: Optional[list[str]] = None
    result: Optional[dict] = None
    error: Optional[str] = None


class GraphState(TypedDict, total=False):
    input_text: str
    clarification: str
    analysis: dict
    questions: list
    generation: dict
    needs_clarification: bool
    error: str