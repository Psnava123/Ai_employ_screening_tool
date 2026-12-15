from src.state import ScreeningState

def input_guard_node(state: ScreeningState) -> ScreeningState:
    """
    Guard node to ensure that the required inputs are present before proceeding.
    Raises ValueError if any required input is missing.
    """
    MAX_CHARS = 50_000
    raw_text=(state.get("raw_resume_text") or "").strip()
    project_text=(state.get("raw_project_text") or "").strip()
    saved_project=state.get("parsed_project") 
    
    errors=[]
    
    if len(raw_text)<34:
        errors.append("Resume text is missing or too short.")
    elif len(raw_text) > MAX_CHARS:
            errors.append(f"Resume text is too long (over {MAX_CHARS} characters).")
    
    if saved_project is None and len(project_text)<34:
        errors.append("Project description is missing or too short.")
    elif saved_project is None and len(project_text) > MAX_CHARS:
            errors.append(f"Project description is too long (over {MAX_CHARS} characters).")
    
    
    if errors:
        return {
            "is_valid": False,
            "errors": errors,
            "retry_count": 0,
            }
    
    return {
            "is_valid": True,
            "retry_count": 0
        }