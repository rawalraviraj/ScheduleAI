"""Generate page: run solvers, validate schedules, inspect lectures, and export timetables."""

from __future__ import annotations

import streamlit as st

from algorithms.backtracking import BacktrackingCSPSolver
from algorithms.cp_sat import CpSatSolver
from algorithms.greedy import GreedySolver
from core.models import ProblemDataset, ScheduleAssignment, SoftConstraintWeights, TimetableSolution
from core.validator import validate_solution
from utils.export import export_solution_csv, export_solution_excel
from utils.visualization import build_timetable_grid, filter_assignments

st.title("Generate timetable")
st.caption("Select an AI scheduling algorithm, generate a timetable, and audit it with the independent validator.")

ds: ProblemDataset = st.session_state["dataset"]
weights: SoftConstraintWeights = st.session_state["weights"]

ALGORITHMS = {
    "OR-Tools CP-SAT": CpSatSolver,
    "Backtracking CSP (MRV+LCV+FC)": BacktrackingCSPSolver,
    "Greedy": GreedySolver,
}


@st.dialog("Lecture details")
def _show_lecture_dialog(problem: ProblemDataset, assignment: ScheduleAssignment) -> None:
    teachers = problem.teacher_map()
    subjects = problem.subject_map()
    groups = problem.group_map()
    rooms = problem.room_map()
    tc = problem.time_config

    subj = subjects.get(assignment.subject_id)
    teacher = teachers.get(assignment.teacher_id)
    grp = groups.get(assignment.group_id)
    room = rooms.get(assignment.room_id)
    day_name = tc.days[assignment.day] if assignment.day < len(tc.days) else str(assignment.day)
    periods = ", ".join(
        tc.period_labels[p] if p < len(tc.period_labels) else f"P{p + 1}"
        for p in assignment.occupied_periods()
    )

    st.markdown(f"### {subj.name if subj else assignment.subject_id}")
    st.markdown(f"- **Session ID:** `{assignment.session_id}`")
    st.markdown(f"- **Professor:** {teacher.name if teacher else assignment.teacher_id}")
    st.markdown(f"- **Student group:** {grp.name if grp else assignment.group_id}")
    st.markdown(
        f"- **Classroom:** {room.name if room else assignment.room_id} "
        f"({room.room_type if room else ''}, cap {room.capacity if room else '?'})"
    )
    st.markdown(f"- **Day & time:** {day_name} — {periods}")
    st.markdown(f"- **Duration:** {assignment.duration} period(s)")


with st.container(border=True):
    c_alg, c_time, c_btn = st.columns([2, 1, 1], vertical_alignment="bottom")
    selected_alg = c_alg.selectbox("Scheduling algorithm", list(ALGORITHMS.keys()), index=0)
    time_limit = c_time.number_input("Time limit (s)", min_value=1.0, max_value=60.0, value=15.0, step=1.0)
    run_clicked = c_btn.button("Generate schedule", type="primary", icon=":material/play_arrow:", width="stretch")

if run_clicked:
    solver = ALGORITHMS[selected_alg]()
    with st.spinner(f"Running {selected_alg}..."):
        solution = solver.solve(ds, weights=weights, time_limit_s=float(time_limit))
        validation = validate_solution(ds, solution, weights=weights)
    st.session_state["solutions"][selected_alg] = solution
    st.session_state["validations"][selected_alg] = validation
    st.session_state["active_algorithm"] = selected_alg

active_alg = st.session_state.get("active_algorithm")
if active_alg and active_alg in st.session_state["solutions"]:
    sol: TimetableSolution = st.session_state["solutions"][active_alg]
    val = st.session_state["validations"][active_alg]

    # Status banner
    if val.is_valid:
        st.success(
            f"Validated conflict-free schedule ({sol.metrics.status}) — "
            f"{val.sessions_scheduled}/{val.total_sessions} sessions scheduled.",
            icon=":material/verified:",
            title=f"{active_alg} succeeded",
        )
    elif sol.infeasibility_reasons:
        st.error(
            "\n".join(f"- {r}" for r in sol.infeasibility_reasons),
            icon=":material/error:",
            title=f"{active_alg}: Problem is infeasible ({sol.metrics.status})",
        )
    else:
        st.warning(
            f"Solver status: {sol.metrics.status}. Scheduled {val.sessions_scheduled}/{val.total_sessions} sessions; "
            f"{len(val.hard_violations)} hard violation(s) detected by independent validator.",
            icon=":material/warning:",
        )

    # KPI strip
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Hard violations", len(val.hard_violations))
    k2.metric("Soft penalty (P)", f"{val.total_penalty:.1f}")
    k3.metric("Execution time", f"{sol.metrics.execution_time_s:.3f} s")
    k4.metric("Room utilization", f"{val.room_utilization_pct:.1f}%")
    k5.metric("Student / Prof gaps", f"{val.student_idle_periods} / {val.professor_idle_periods}")

    if sol.assignments:
        st.subheader("Weekly timetable", anchor=False)
        view_options = (
            ["Student Group", "Professor", "Classroom"]
            if ds.institution_mode == "simple"
            else ["Student Group", "Professor", "Classroom", "Department"]
        )
        view_mode = st.segmented_control(
            "View timetable by",
            view_options,
            default="Student Group",
        )

        if view_mode == "Student Group":
            options = {g.name: g.id for g in ds.student_groups}
        elif view_mode == "Professor":
            options = {t.name: t.id for t in ds.teachers}
        elif view_mode == "Classroom":
            options = {r.name: r.id for r in ds.classrooms}
        else:
            depts = sorted({s.department for s in ds.subjects})
            options = {d: d for d in depts}

        chosen_label = st.selectbox(f"Select {view_mode}", list(options.keys()))
        entity_id = options[chosen_label]
        grid_df = build_timetable_grid(ds, sol, view_mode, entity_id)
        st.dataframe(
            grid_df,
            width="stretch",
            alt=f"Weekly timetable grid for {view_mode} {chosen_label}",
        )

        # Lecture inspection dialog trigger
        filtered_assigns = filter_assignments(ds, sol, view_mode, entity_id)
        if filtered_assigns:
            subjects = ds.subject_map()
            tc = ds.time_config
            inspect_labels = {
                f"{tc.days[a.day]} P{a.start_period + 1} — "
                f"{subjects[a.subject_id].name if a.subject_id in subjects else a.subject_id} ({a.session_id})": a
                for a in sorted(filtered_assigns, key=lambda x: (x.day, x.start_period))
            }
            ic1, ic2 = st.columns([3, 1], vertical_alignment="bottom")
            chosen_lec = ic1.selectbox("Inspect lecture details", list(inspect_labels.keys()))
            if ic2.button("View details", icon=":material/info:", width="stretch"):
                _show_lecture_dialog(ds, inspect_labels[chosen_lec])

        # Exports
        st.subheader("Export schedule", anchor=False)
        ex1, ex2 = st.columns(2)
        ex1.download_button(
            "Download CSV",
            data=export_solution_csv(ds, sol),
            file_name="scheduleai_timetable.csv",
            mime="text/csv",
            icon=":material/download:",
            width="stretch",
        )
        ex2.download_button(
            "Download Excel workbook (.xlsx)",
            data=export_solution_excel(ds, sol),
            file_name="scheduleai_timetable.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            icon=":material/table_view:",
            width="stretch",
        )
else:
    st.info("Click **Generate schedule** above to solve the active dataset.", icon=":material/info:")
