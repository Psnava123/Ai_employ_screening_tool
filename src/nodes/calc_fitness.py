from src.config import get_llm
from src.state import FitnessReasonOutput,ScreeningState

def calc_fitness_node(state: ScreeningState) -> dict:
        
        
        parsed_project = state.get("parsed_project")
        skill_readiness = state.get("skill_readiness") or []
        
        if not parsed_project or not parsed_project.required_skills:
         return {
            "fitness_percentage": 0.0,
            "reason_details": "No required skills were available to calculate fitness.",
            "matching_skills": [],
            "missing_skills": [],
            "errors": ["Missing parsed_project during fitness calculation."],
          }
        score_lookup={skill.skill_name.strip().lower(): skill.readiness_percentage for skill in skill_readiness}
        # 1. Pure Python weighted average math
        total_weighted_score = 0.0
        total_weight = 0

        for req in parsed_project.required_skills:
            key = req.name.strip().lower()
            score = score_lookup.get(key, 0)  # Missing skill counts as 0
            weight = max(1, req.importance)
            total_weighted_score += score * weight
            total_weight += weight

        fitness_percentage = round(total_weighted_score / total_weight, 1) if total_weight > 0 else 0.0

        # Safe Python backup lists in case the AI summary call fails
        fallback_matching = [
            s.skill_name for s in skill_readiness if s.readiness_percentage >= 60
        ]
        fallback_missing = [
            req.name
            for req in parsed_project.required_skills
            if score_lookup.get(req.name.strip().lower(), 0) < 40
        ]
    # 2. Ask AI to write a clean, human-readable reason based on the exact score
        breakdown_text = "\n".join(
            f"- {s.skill_name}: {s.readiness_percentage}% ({s.evidence})"
            for s in skill_readiness
        )

        system_prompt = (
            "You are a clear, honest hiring assistant. "
            "Explain why this employee got their exact fitness score in 2 to 4 plain sentences. "
            "List their matching_skills (strong skills, usually 60% or higher) and "
            "missing_skills (weak or missing skills, usually below 40%). "
            "Base everything ONLY on the scores and evidence provided."
        )

        human_prompt = (
            f"Project Role: {parsed_project.role_summary}\n"
            f"Calculated Overall Fitness Score: {fitness_percentage}%\n\n"
            f"Per-Skill Breakdown:\n{breakdown_text}"
        )

        try:
            llm = get_llm().with_structured_output(FitnessReasonOutput)
            summary = llm.invoke([
                ("system", system_prompt),
                ("human", human_prompt),
            ])
            return {
                "fitness_percentage": fitness_percentage,
                "reason_details": summary.reason_details,
                "matching_skills": summary.matching_skills,
                "missing_skills": summary.missing_skills,
            }

        except Exception:
            # Fallback to plain Python summary if OpenAI hiccups
            fallback_reason = (
                f"Overall fitness is {fitness_percentage}%. "
                f"Strong areas: {', '.join(fallback_matching) if fallback_matching else 'None'}. "
                f"Gaps: {', '.join(fallback_missing) if fallback_missing else 'None'}."
            )
            return {
                "fitness_percentage": fitness_percentage,
                "reason_details": fallback_reason,
                "matching_skills": fallback_matching,
                "missing_skills": fallback_missing,
        }