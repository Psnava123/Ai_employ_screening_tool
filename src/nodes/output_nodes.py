from src.state import ScreeningState


def format_output_node(state: ScreeningState) -> dict:
    """
    Packs all checked scores, reasons, and employee contact info into
    one clean dictionary for Streamlit or FastAPI.
    """
    emp = state.get("employee_details")
    skill_readiness = state.get("skill_readiness") or []

    clean_output = {
        "status": "success",
        "employee_details": emp.model_dump() if emp else {
            "email": None,
            "phone": None,
            "employee_id": None,
        },
        "fitness_percentage": state.get("fitness_percentage", 0.0),
        "reason_details": state.get("reason_details", ""),
        "matching_skills": state.get("matching_skills") or [],
        "missing_skills": state.get("missing_skills") or [],
        "skill_readiness": [s.model_dump() for s in skill_readiness],
        "warnings": state.get("errors") or [],
    }

    return {"final_output": clean_output}


def fallback_error_node(state: ScreeningState) -> dict:
    """
    Safety net node. Always returns a clean, predictable error dictionary
    so the UI or API never crashes when something goes wrong.
    """
    emp = state.get("employee_details")
    errors = state.get("errors") or ["Screening failed due to an unknown error."]

    error_output = {
        "status": "error",
        "errors": errors,
        "employee_details": emp.model_dump() if emp else {
            "email": None,
            "phone": None,
            "employee_id": None,
        },
        "fitness_percentage": None,
        "reason_details": "",
        "matching_skills": [],
        "missing_skills": [],
        "skill_readiness": [],
    }

    return {"final_output": error_output}