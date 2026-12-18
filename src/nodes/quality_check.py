from src.state import ScreeningState

MAX_RETRIES = 2


def quality_check_node(state: ScreeningState) -> dict:
    """
    Checks the AI's scores and reason before showing them to the user.
    If anything looks wrong, adds feedback and bumps retry_count.
    """
    parsed_project = state.get("parsed_project")
    parsed_resume = state.get("parsed_resume")
    skill_readiness = state.get("skill_readiness") or []
    fitness_percentage = state.get("fitness_percentage")
    reason_details = (state.get("reason_details") or "").strip()
    current_retries = state.get("retry_count") or 0

    issues = []

    # 1. Check that every required skill was graded once (no skips, no repeats)
    if not parsed_project or not parsed_project.required_skills:
        issues.append("Project required skills are missing.")
    else:
        expected_skills = {
            s.name.strip().lower(): s.name
            for s in parsed_project.required_skills
        }
        graded_names = [s.skill_name.strip().lower() for s in skill_readiness]

        missing = [
            original_name
            for key, original_name in expected_skills.items()
            if key not in graded_names
        ]
        if missing:
            issues.append(f"Missing skill grades for: {', '.join(missing)}.")

        if len(graded_names) != len(set(graded_names)):
            issues.append("Same skill was graded more than once.")

    # 2. Check every skill score is between 0 and 100 and has proof
    if not skill_readiness:
        issues.append("No skill grades were returned.")
    else:
        for item in skill_readiness:
            if not (0 <= item.readiness_percentage <= 100):
                issues.append(
                    f"Score for {item.skill_name} must be 0 to 100, got {item.readiness_percentage}."
                )
            if not item.evidence or not item.evidence.strip():
                issues.append(f"Proof (evidence) is blank for {item.skill_name}.")

    # 3. Check overall fitness score and reason
    if fitness_percentage is None or not (0.0 <= fitness_percentage <= 100.0):
        issues.append(f"Overall fitness score is invalid: {fitness_percentage}.")
    if len(reason_details) < 10:
        issues.append("Final reason is missing or too short.")

    # 4. Catch crazy hallucination: a totally blank resume should never score above 20%
    if parsed_resume is not None:
        has_any_info = any([
            parsed_resume.work_experience,
            parsed_resume.projects,
            parsed_resume.certifications,
            parsed_resume.other_skills,
        ])
        if not has_any_info and (fitness_percentage or 0) > 20:
            issues.append(
                "Resume is completely empty, so fitness score cannot be above 20%."
            )

    # Everything looks good!
    if not issues:
        return {
            "is_valid": True,
            "validation_feedback": None,
        }

    # Something is wrong -> increase retry count and save feedback for the AI
    next_retry_count = current_retries + 1
    feedback_text = " ".join(issues)

    result = {
        "is_valid": False,
        "retry_count": next_retry_count,
        "validation_feedback": feedback_text,
    }

    # If all 2 retries are used up, log a final error so the graph goes to the Safety Net
    if next_retry_count > MAX_RETRIES:
        result["errors"] = [
            f"Quality check failed after {MAX_RETRIES} retries: {feedback_text}"
        ]

    return result