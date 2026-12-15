import operator
from typing import Annotated, Optional, TypedDict
from pydantic import BaseModel, Field


# ==========================================
# 1. STRICT DATA FORMS (Pydantic Models)
# ==========================================

class RequiredSkill(BaseModel):
    """One skill needed for the project."""
    name: str = Field(description="Name of the required skill (e.g., Python, Java, Web Dev).")
    importance: int = Field(
        default=3,
        ge=1,
        le=5,
        description="How important this skill is for the project: 1 (nice to have) to 5 (must have)."
    )
    context: str = Field(description="Short note on how this skill is used in the project.")


class ParsedProject(BaseModel):
    """Clean, structured version of the Project Description."""
    role_summary: str = Field(description="A short 1-2 sentence summary of what the project role needs.")
    required_skills: list[RequiredSkill] = Field(
        description="List of all key technical and domain skills needed for the project."
    )


class EmployeeDetails(BaseModel):
    """Basic employee contact and ID details."""
    email: Optional[str] = Field(default=None, description="Employee email address.")
    phone: Optional[str] = Field(default=None, description="Employee phone number.")
    employee_id: Optional[str] = Field(default=None, description="Employee ID, Staff ID, or PS ID.")


class ParsedResume(BaseModel):
    """Resume neatly sorted into clear buckets."""
    projects: list[str] = Field(default_factory=list, description="Projects the employee worked on.")
    certifications: list[str] = Field(default_factory=list, description="Certificates and courses completed.")
    work_experience: list[str] = Field(default_factory=list, description="Past jobs, roles, and duration.")
    other_skills: list[str] = Field(default_factory=list, description="Other skills listed on the resume.")


class SkillReadiness(BaseModel):
    """Readiness score for one required project skill."""
    skill_name: str = Field(description="Exact name of the required skill from the project.")
    readiness_percentage: int = Field(
        ge=0,
        le=100,
        description="Score from 0 to 100 based on projects, certifications, and work experience."
    )
    evidence: str = Field(description="Short reason explaining why the employee got this score.")


class SkillEvaluationOutput(BaseModel):
    """Wrapper list returned by the Skill Grader AI node."""
    skills: list[SkillReadiness] = Field(description="Readiness score for every required project skill.")


class FitnessReasonOutput(BaseModel):
    """Clear explanation written by the Final Judge AI node."""
    reason_details: str = Field(description="Clear explanation of why the employee fits or does not fit.")
    matching_skills: list[str] = Field(default_factory=list, description="Skills where the employee is strong.")
    missing_skills: list[str] = Field(default_factory=list, description="Required skills that are missing or weak.")


# ==========================================
# 2. SHARED LANGGRAPH NOTEBOOK (State)
# ==========================================

class ScreeningState(TypedDict, total=False):
    # --- Inputs ---
    raw_project_text: str
    raw_resume_text: str

    # --- Parsed Data ---
    parsed_project: Optional[ParsedProject]
    employee_details: Optional[EmployeeDetails]
    parsed_resume: Optional[ParsedResume]

    # --- Scores & Reasoning ---
    skill_readiness: list[SkillReadiness]
    fitness_percentage: float
    reason_details: str
    matching_skills: list[str]
    missing_skills: list[str]

    # --- Safety, Retries & Error Tracking ---
    # Annotated with operator.add so parallel nodes append errors safely instead of crashing
    errors: Annotated[list[str], operator.add]
    validation_feedback: Optional[str]
    retry_count: int
    is_valid: bool

    # --- Final Clean Package for the App ---
    final_output: Optional[dict]