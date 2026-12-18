from langgraph.graph import END, START, StateGraph

from src import state
from src.state import ScreeningState
from src.nodes.input_guard import input_guard_node
from src.nodes.parse_project import parse_project_node
from src.nodes.extract_info import extract_employee_info_node
from src.nodes.parse_resume import parse_resume_node
from src.nodes.evaluate_skills import evaluate_skills_node
from src.nodes.calc_fitness import calc_fitness_node
from src.nodes.quality_check import MAX_RETRIES, quality_check_node
from src.nodes.output_nodes import fallback_error_node, format_output_node


def route_after_guard(state: ScreeningState) -> str:
    """
    Routes to the next node after input_guard_node.
    If input is invalid, goes to fallback_error_node.
    """
    if not state.get("is_valid"):
        return "fallback_error"    
    if state.get("parsed_project"):
        return ["parse_resume", "extract_employee_info"]
    else:
        return "parse_project"  
def route_after_parse_project(state: ScreeningState) -> str| list[str]:
    """
    Routes to the next node after parse_project_node.
    If project parsing fails, goes to fallback_error_node.
    """
    if state.get("parsed_project") and state.get("is_valid", True):
        return ["parse_resume", "extract_employee_info"]
    else:
        return "fallback_error"  
def route_after_quality_check(state: ScreeningState):
    """Good score -> output. Mistake under retry limit -> try again. Else -> error."""
    if state.get("is_valid"):
        return "format_output"
    if (state.get("retry_count") or 0) <= MAX_RETRIES:
        return "evaluate_skills"
    return "fallback_error"            

def build_screening_graph():
                                                          
  """Builds the screening graph with all nodes and routing logic."""
  builder=StateGraph(ScreeningState)
  
  builder.add_node("input_guard", input_guard_node)
  builder.add_node("parse_project", parse_project_node)
  builder.add_node("parse_resume", parse_resume_node)
  builder.add_node("extract_employee_info", extract_employee_info_node)
  builder.add_node("evaluate_skills", evaluate_skills_node)
  builder.add_node("calc_fitness", calc_fitness_node)
  builder.add_node("quality_check", quality_check_node)
  builder.add_node("format_output", format_output_node)
  builder.add_node("fallback_error", fallback_error_node)
  
  builder.add_edge(START, "input_guard")
  builder.add_conditional_edges("input_guard", route_after_guard,
    {
      "parse_project": "parse_project",
      "parse_resume": "parse_resume",
      "extract_employee_info": "extract_employee_info",
      "fallback_error": "fallback_error"
    })
  builder.add_conditional_edges("parse_project", route_after_parse_project,
                {
      "parse_resume": "parse_resume",
      "extract_employee_info": "extract_employee_info",
      "fallback_error": "fallback_error"
    })
  builder.add_edge(["parse_resume","extract_employee_info"], "evaluate_skills")    
  builder.add_edge("evaluate_skills", "calc_fitness")
  builder.add_edge("calc_fitness", "quality_check")
  builder.add_conditional_edges("quality_check", route_after_quality_check,
                {
      "format_output": "format_output",
      "evaluate_skills": "evaluate_skills",
      "fallback_error": "fallback_error"
    })
  builder.add_edge("format_output", END)
  builder.add_edge("fallback_error", END)  
  
  build_graph = builder.compile()
  return build_graph
screening_graph = build_screening_graph()