import os
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv

# 1. Load .env FIRST so OpenAI and LangSmith keys work
load_dotenv()

import streamlit as st
from src.graph import screening_graph
from src.utils.file_loader import extract_text_from_file  # <-- Match your exact path & function name


# ==========================================
# HELPER 1: READ PDF / DOCX / TXT VIA file_loader.py
# ==========================================
def read_uploaded_file(uploaded_file) -> str:
    """Reads PDF, DOCX, or TXT directly using file_loader.py."""
    res = extract_text_from_file(uploaded_file)
    if not res["success"]:
        raise ValueError(res["error"] or "Could not extract text from file.")
    return res["text"]
   


# ==========================================
# HELPER 2: BUILD THE LIVE GRAPH ANIMATION (DOT CODE)
# ==========================================
NODE_LABELS = {
    "START": "START",
    "input_guard": "1. Input Guard",
    "parse_project": "2. Parse Project",
    "parse_resume": "3A. Parse Resume",
    "extract_employee_info": "3B. Extract Info\n(Uses Regex Helper)",
    "evaluate_skills": "4. Evaluate Skills",
    "calc_fitness": "5. Calc Fitness",
    "quality_check": "6. Quality Check",
    "format_output": "7A. Format Output",
    "fallback_error": "7B. Fallback Error",
    "END": "END",
}

ALL_EDGES = [
    ("START", "input_guard"),
    ("input_guard", "parse_project"),
    ("input_guard", "parse_resume"),
    ("input_guard", "extract_employee_info"),
    ("input_guard", "fallback_error"),
    ("parse_project", "parse_resume"),
    ("parse_project", "extract_employee_info"),
    ("parse_project", "fallback_error"),
    ("parse_resume", "evaluate_skills"),
    ("extract_employee_info", "evaluate_skills"),
    ("evaluate_skills", "calc_fitness"),
    ("calc_fitness", "quality_check"),
    ("quality_check", "format_output"),
    ("quality_check", "evaluate_skills"),  # Retry loop
    ("quality_check", "fallback_error"),
    ("format_output", "END"),
    ("fallback_error", "END"),
]


def get_taken_edges(execution_order: list[str], finished: bool) -> set[tuple[str, str]]:
    """Figures out the exact arrows the prompt followed."""
    visited = set(execution_order)
    taken = set()

    if "input_guard" in visited:
        taken.add(("START", "input_guard"))

    # Route after input_guard
    if "parse_project" in visited:
        taken.add(("input_guard", "parse_project"))
        if "parse_resume" in visited:
            taken.add(("parse_project", "parse_resume"))
        if "extract_employee_info" in visited:
            taken.add(("parse_project", "extract_employee_info"))
        if "fallback_error" in visited and "evaluate_skills" not in visited:
            taken.add(("parse_project", "fallback_error"))
    else:
        # Saved project shortcut (skipped parse_project)
        if "parse_resume" in visited:
            taken.add(("input_guard", "parse_resume"))
        if "extract_employee_info" in visited:
            taken.add(("input_guard", "extract_employee_info"))
        if "fallback_error" in visited and "evaluate_skills" not in visited:
            taken.add(("input_guard", "fallback_error"))

    # Fan-in to evaluate_skills
    if "evaluate_skills" in visited:
        if "parse_resume" in visited:
            taken.add(("parse_resume", "evaluate_skills"))
        if "extract_employee_info" in visited:
            taken.add(("extract_employee_info", "evaluate_skills"))

    if "calc_fitness" in visited:
        taken.add(("evaluate_skills", "calc_fitness"))

    if "quality_check" in visited:
        taken.add(("calc_fitness", "quality_check"))

    # Retry loop happened if evaluate_skills ran more than once
    if execution_order.count("evaluate_skills") > 1:
        taken.add(("quality_check", "evaluate_skills"))

    if "format_output" in visited:
        taken.add(("quality_check", "format_output"))
        if finished:
            taken.add(("format_output", "END"))

    if "fallback_error" in visited:
        if "quality_check" in visited:
            taken.add(("quality_check", "fallback_error"))
        if finished:
            taken.add(("fallback_error", "END"))

    return taken


def build_graph_dot(
    execution_order: list[str],
    active_node: str | None = None,
    finished: bool = False,
) -> str:
    """Draws the 9-node graph with colors showing the live route."""
    visited = set(execution_order)
    taken_edges = get_taken_edges(execution_order, finished)

    lines = [
        "digraph ScreeningGraph {",
        '  rankdir=TB;',
        '  nodesep=0.35;',
        '  ranksep=0.35;',
        '  node [shape=box, style="rounded,filled", fontname="Arial", fontsize=10];',
    ]

    for node_id, label in NODE_LABELS.items():
        if node_id in ("START", "END"):
            shape = "oval"
            if node_id == "START" and execution_order:
                fill, border = "#BBF7D0", "#16A34A"
            elif node_id == "END" and finished:
                fill, border = "#BBF7D0", "#16A34A"
            else:
                fill, border = "#F3F4F6", "#9CA3AF"
        else:
            shape = "box"
            if node_id == active_node and not finished:
                fill, border = "#FEF08A", "#CA8A04"  # Bright yellow = running now
            elif node_id == "fallback_error" and node_id in visited:
                fill, border = "#FECACA", "#DC2626"  # Red = error path
            elif node_id in visited:
                fill, border = "#BBF7D0", "#16A34A"  # Green = done
            else:
                fill, border = "#F3F4F6", "#9CA3AF"  # Gray = not used

        penwidth = "2.5" if (node_id == active_node or node_id in visited) else "1.0"
        lines.append(
            f'  {node_id} [label="{label}", shape={shape}, fillcolor="{fill}", color="{border}", penwidth={penwidth}];'
        )

    for src, dst in ALL_EDGES:
        if (src, dst) in taken_edges:
            if (src, dst) == ("quality_check", "evaluate_skills"):
                style = 'color="#EA580C", penwidth=2.5, label="Retry"'
            elif dst == "fallback_error":
                style = 'color="#DC2626", penwidth=2.5'
            else:
                style = 'color="#16A34A", penwidth=2.5'
        else:
            style = 'color="#D1D5DB", style=dashed, penwidth=1.0'
        lines.append(f"  {src} -> {dst} [{style}];")

    lines.append("}")
    return "\n".join(lines)


# ==========================================
# PAGE SETUP & SESSION MEMORY
# ==========================================
st.set_page_config(page_title="Employee Screening Tool", layout="wide")
st.title("Employee Screening Tool")
st.write("Upload a PDF/DOCX/TXT resume (or paste text) and watch your 9-node LangGraph run live.")

if "parsed_project" not in st.session_state:
    st.session_state.parsed_project = None
if "last_project_text" not in st.session_state:
    st.session_state.last_project_text = ""

# ==========================================
# INPUT BOXES
# ==========================================
col1, col2 = st.columns(2)

with col1:
    st.subheader("1. Project Description")
    project_file = st.file_uploader(
        "Upload Project Description (PDF, DOCX, or TXT - optional)",
        type=["pdf", "docx", "txt"],
        key="project_upload",
    )
    project_text = st.text_area(
        "Or paste the project description here:",
        height=200,
        placeholder="Paste job / project description...",
    )
    if project_file is not None:
        try:
            loaded_text = read_uploaded_file(project_file)
            if loaded_text.strip():
                project_text = loaded_text
                st.success(f"Loaded project text from {project_file.name}")
            else:
                st.error(f"No text found in {project_file.name}. (It may be a scanned image PDF or empty.)")
        except Exception as exc:
            st.error(f"Could not read project file: {exc}")

with col2:
    st.subheader("2. Employee Resume")
    resume_file = st.file_uploader(
        "Upload Resume (PDF, DOCX, or TXT)",
        type=["pdf", "docx", "txt"],
        key="resume_upload",
    )
    resume_text = st.text_area(
        "Or paste the resume text here:",
        height=200,
        placeholder="Paste employee resume...",
    )
    if resume_file is not None:
        try:
            loaded_text = read_uploaded_file(resume_file)
            if loaded_text.strip():
                resume_text = loaded_text
                st.success(f"Loaded resume text from {resume_file.name}")
            else:
                st.error(f"No text found in {resume_file.name}. (It may be a scanned image PDF or empty.)")
        except Exception as exc:
            st.error(f"Could not read resume file: {exc}")
clean_project = (project_text or "").strip()
clean_resume = (resume_text or "").strip()

# Reset saved project if the project text changed
if clean_project != st.session_state.last_project_text:
    st.session_state.parsed_project = None

# ==========================================
# RUN GRAPH WITH LIVE ANIMATION
# ==========================================
if st.button("Screen Employee", type="primary"):

    if not clean_project or not clean_resume:
        st.warning("Please enter both a project description and a resume.")
    else:
        inputs = {
            "raw_project_text": clean_project,
            "raw_resume_text": clean_resume,
        }
        if st.session_state.parsed_project is not None:
            inputs["parsed_project"] = st.session_state.parsed_project

        st.divider()
        st.subheader("Live Graph Execution Route")

        graph_col, log_col = st.columns([3, 2])
        graph_box = graph_col.empty()
        log_box = log_col.empty()

        execution_order: list[str] = []
        step_logs: list[str] = []
        final_output = {}
        latest_parsed_project = None

        # Draw initial gray graph before first node runs
        graph_box.graphviz_chart(build_graph_dot(execution_order, active_node="START"))
        log_box.info("Starting 9-node workflow...")

        step_start = time.perf_counter()

        # Stream node-by-node updates live!
        for chunk in screening_graph.stream(
            inputs,
            config={
                "run_name": "Streamlit - Screen Employee",
                "tags": ["streamlit-ui"],
            },
            stream_mode="updates",
        ):
            for node_name, node_data in chunk.items():
                elapsed = time.perf_counter() - step_start
                step_start = time.perf_counter()

                execution_order.append(node_name)
                step_logs.append(f"**{len(execution_order)}. `{node_name}`** finished ({elapsed:.2f}s)")

                if isinstance(node_data, dict):
                    if node_data.get("parsed_project") is not None:
                        latest_parsed_project = node_data["parsed_project"]
                    if node_data.get("final_output") is not None:
                        final_output = node_data["final_output"]

                # Animate this node lighting up in yellow, then move to the next
                graph_box.graphviz_chart(
                    build_graph_dot(execution_order, active_node=node_name, finished=False)
                )
                log_box.markdown("\n\n".join(step_logs))
                time.sleep(0.35)  # Small pause so your eyes can follow the animation

        # Draw final completed route (all visited nodes green / red, END lit up)
        graph_box.graphviz_chart(
            build_graph_dot(execution_order, active_node=None, finished=True)
        )
        route_summary = " → ".join(execution_order)
        step_logs.append(f"**Route followed:** `{route_summary}`")
        log_box.markdown("\n\n".join(step_logs))

        # Save parsed_project for next resume
        if latest_parsed_project is not None:
            st.session_state.parsed_project = latest_parsed_project
            st.session_state.last_project_text = clean_project 

        # ==========================================
        # SHOW FINAL SCREENING RESULT
        # ==========================================
        st.divider()

        if not final_output or final_output.get("status") == "error":
            st.error("Screening stopped at Fallback Error.")
            for err in final_output.get("errors", []):
                st.write(f"- {err}")
        else:
            score_col, info_col = st.columns([1, 2])

            with score_col:
                st.metric("Overall Fitness Score", f"{final_output.get('fitness_percentage', 0)}%")

            with info_col:
                emp = final_output.get("employee_details") or {}
                st.write("**Employee Details (Extracted via Regex Helper + AI):**")
                st.write(
                    f"Email: `{emp.get('email') or 'Not found'}` | "
                    f"Phone: `{emp.get('phone') or 'Not found'}` | "
                    f"Employee ID: `{emp.get('employee_id') or 'Not found'}`"
                )

            st.subheader("Why This Score?")
            st.info(final_output.get("reason_details", "No reason provided."))

            m_col, g_col = st.columns(2)
            with m_col:
                st.subheader("Matching Skills")
                matching = final_output.get("matching_skills") or []
                st.write(", ".join(matching) if matching else "None")

            with g_col:
                st.subheader("Missing / Weak Skills")
                missing = final_output.get("missing_skills") or []
                st.write(", ".join(missing) if missing else "None")

            st.subheader("Skill-by-Skill Breakdown")
            skills = final_output.get("skill_readiness") or []
            if skills:
                st.table(skills)