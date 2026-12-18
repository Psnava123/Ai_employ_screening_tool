import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.state import (
    EmployeeDetails,
    ParsedProject,
    ParsedResume,
    RequiredSkill,
    SkillReadiness,
)
from src.nodes.quality_check import quality_check_node
from src.nodes.output_nodes import fallback_error_node, format_output_node


SAMPLE_PROJECT = ParsedProject(
    role_summary="Backend Python developer",
    required_skills=[
        RequiredSkill(name="Python", importance=5, context="Core backend"),
        RequiredSkill(name="FastAPI", importance=4, context="REST APIs"),
        RequiredSkill(name="Docker", importance=2, context="Deployment"),
    ],
)

SAMPLE_RESUME = ParsedResume(
    work_experience=["3 years Python and FastAPI developer at ABC Tech"],
    projects=["Built payment API in Python"],
    certifications=[],
    other_skills=["Python", "FastAPI"],
)

GOOD_SCORES = [
    SkillReadiness(skill_name="Python", readiness_percentage=90, evidence="3 years work experience"),
    SkillReadiness(skill_name="FastAPI", readiness_percentage=85, evidence="Built REST APIs at work"),
    SkillReadiness(skill_name="Docker", readiness_percentage=0, evidence="Not mentioned in resume"),
]

SAMPLE_EMP = EmployeeDetails(
    email="rahul@company.com",
    phone="+91 9876543210",
    employee_id="EMP-1042",
)


def make_good_state() -> dict:
    return {
        "parsed_project": SAMPLE_PROJECT,
        "parsed_resume": SAMPLE_RESUME,
        "employee_details": SAMPLE_EMP,
        "skill_readiness": GOOD_SCORES,
        "fitness_percentage": 71.8,
        "reason_details": "Strong in Python and FastAPI from 3 years of work, but missing Docker.",
        "matching_skills": ["Python", "FastAPI"],
        "missing_skills": ["Docker"],
        "retry_count": 0,
        "errors": [],
    }


def record(results: list, name: str, passed: bool, info: str = ""):
    status = "PASS" if passed else "FAIL"
    print(f"[{status}] {name}" + (f"  --> {info}" if not passed and info else ""))
    results.append((name, passed))


def main():
    results = []
    print("\n====================================================")
    print("  TEST SUITE: QUALITY CHECK & OUTPUT NODES (FREE)")
    print("====================================================\n")

    # Test 01: Clean happy path passes quality check
    out1 = quality_check_node(make_good_state())
    record(
        results,
        "Test 01: Good state passes quality check",
        out1.get("is_valid") is True and out1.get("validation_feedback") is None,
        str(out1),
    )

    # Test 02: AI forgot to grade Docker
    s2 = make_good_state()
    s2["skill_readiness"] = GOOD_SCORES[:2]  # Dropped Docker
    out2 = quality_check_node(s2)
    record(
        results,
        "Test 02: Catches missing required skill (Docker)",
        out2.get("is_valid") is False
        and out2.get("retry_count") == 1
        and "Docker" in (out2.get("validation_feedback") or ""),
        str(out2),
    )

    # Test 03: AI graded Python twice (even with different case)
    s3 = make_good_state()
    s3["skill_readiness"] = GOOD_SCORES + [
        SkillReadiness(skill_name="python", readiness_percentage=80, evidence="Duplicate entry")
    ]
    out3 = quality_check_node(s3)
    record(
        results,
        "Test 03: Catches duplicate skill grade",
        out3.get("is_valid") is False
        and "more than once" in (out3.get("validation_feedback") or ""),
        str(out3),
    )

    # Test 04: Blank evidence caught
    s4 = make_good_state()
    s4["skill_readiness"] = [
        SkillReadiness(skill_name="Python", readiness_percentage=90, evidence="   "),
        GOOD_SCORES[1],
        GOOD_SCORES[2],
    ]
    out4 = quality_check_node(s4)
    record(
        results,
        "Test 04: Catches blank evidence text",
        out4.get("is_valid") is False
        and "blank" in (out4.get("validation_feedback") or "").lower(),
        str(out4),
    )

    # Test 05: Too-short or missing reason caught
    s5 = make_good_state()
    s5["reason_details"] = "Good."
    out5 = quality_check_node(s5)
    record(
        results,
        "Test 05: Catches missing/short reason_details",
        out5.get("is_valid") is False
        and "reason" in (out5.get("validation_feedback") or "").lower(),
        str(out5),
    )

    # Test 06: Empty resume with fake high score (85%) caught
    s6 = make_good_state()
    s6["parsed_resume"] = ParsedResume()  # Totally blank
    s6["fitness_percentage"] = 85.0
    out6 = quality_check_node(s6)
    record(
        results,
        "Test 06: Blocks empty resume getting high score",
        out6.get("is_valid") is False
        and "empty" in (out6.get("validation_feedback") or "").lower(),
        str(out6),
    )

    # Test 07: Max retries exceeded logs final error
    s7 = make_good_state()
    s7["skill_readiness"] = []  # Force failure
    s7["retry_count"] = 2  # Already retried twice
    out7 = quality_check_node(s7)
    record(
        results,
        "Test 07: Stops after max retries and logs error",
        out7.get("is_valid") is False
        and out7.get("retry_count") == 3
        and len(out7.get("errors", [])) == 1,
        str(out7),
    )

    # Test 08: format_output_node packs clean success dictionary
    out8 = format_output_node(make_good_state())["final_output"]
    record(
        results,
        "Test 08: format_output_node builds clean success output",
        out8["status"] == "success"
        and out8["fitness_percentage"] == 71.8
        and out8["employee_details"]["email"] == "rahul@company.com"
        and len(out8["skill_readiness"]) == 3,
        str(out8),
    )

    # Test 09: format_output_node does not crash when employee_details is None
    s9 = make_good_state()
    s9["employee_details"] = None
    out9 = format_output_node(s9)["final_output"]
    record(
        results,
        "Test 09: format_output_node handles None employee_details",
        out9["status"] == "success"
        and out9["employee_details"]["email"] is None,
        str(out9),
    )

    # Test 10: fallback_error_node packs clean error dictionary
    s10 = {"errors": ["Resume text is empty."], "employee_details": None}
    out10 = fallback_error_node(s10)["final_output"]
    record(
        results,
        "Test 10: fallback_error_node builds clean error output",
        out10["status"] == "error"
        and out10["fitness_percentage"] is None
        and "Resume text is empty." in out10["errors"],
        str(out10),
    )

    passed = sum(1 for _, ok in results if ok)
    print("\n====================================================")
    print(f"  FINAL RESULT: {passed} / {len(results)} TESTS PASSED")
    print("====================================================\n")


if __name__ == "__main__":
    main()