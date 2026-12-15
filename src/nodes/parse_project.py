from src.config import get_llm
from src.state import ScreeningState, ParsedProject

def parse_project_node(state: ScreeningState) -> dict:
    project_text = state.get("raw_project_text")
    
    system_prompt = ("You are a careful technical project analyst. "
        "Read the project description and pull out a short role summary and "
        "every required technical or domain skill. "
        "Rate each skill's importance from 1 (nice to have) to 5 (must have). "
        "Only list skills actually mentioned or clearly needed by the project.")
    
    try :
        llm=get_llm().with_structured_output(ParsedProject)
        parsed_project = llm.invoke([("system", system_prompt),
            ("human", f"Project Description:\n{project_text}")])
        if not parsed_project or not parsed_project.required_skills:
            return {
                "is_valid": False,
                "errors": ["Could not find any required skills in the project description."]
            }
        return {
            "is_valid": True,
            "parsed_project": parsed_project,
            "retry_count": 0
        }
    except Exception as e:
        return {
            "is_valid": False,
            "errors": [f"Error parsing project description: {str(e)}"],
        }