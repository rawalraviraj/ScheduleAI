"""Configure page: inspect/edit entities, time slots, fixed sessions, JSON & CSV import/export."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from core.models import (
    Classroom,
    ProblemDataset,
    StudentGroup,
    Subject,
    Teacher,
    TeachingAssignment,
    TimeSlotConfig,
)
from utils.data_loader import load_from_csv_frames, parse_fixed_slots, parse_slot_list

st.title("Configure dataset")
st.caption(
    "Edit professors, classrooms, student groups, subjects, teaching assignments, bell schedules, "
    "or save/load your school configuration."
)

ds: ProblemDataset = st.session_state["dataset"]
is_simple = ds.institution_mode == "simple"

mode_options = {
    "Simple (School / Single Dept)": "simple",
    "Multi-Department (Cross-Department)": "multi_department",
}
current_mode_label = (
    "Simple (School / Single Dept)" if is_simple else "Multi-Department (Cross-Department)"
)
selected_mode_label = st.segmented_control(
    "Institution mode",
    list(mode_options.keys()),
    default=current_mode_label,
    help="Simple mode hides department complexity for schools. Multi-Department mode enables cross-department teaching.",
)
if selected_mode_label and mode_options[selected_mode_label] != ds.institution_mode:
    ds.institution_mode = mode_options[selected_mode_label]
    st.rerun()

tab_teachers, tab_rooms, tab_groups, tab_subjects, tab_assign, tab_time, tab_io = st.tabs(
    [
        "Professors",
        "Classrooms",
        "Student groups",
        "Subjects",
        "Teaching assignments",
        "Time slots & breaks",
        "Save / Load (JSON & CSV)",
    ]
)

with tab_teachers:
    t_rows = []
    for t in ds.teachers:
        row_dict = {
            "id": t.id,
            "name": t.name,
            "unavailable_slots": ";".join(f"{d}:{p}" for d, p in t.unavailable_slots),
            "preferred_slots": ";".join(f"{d}:{p}" for d, p in t.preferred_slots),
        }
        if not is_simple:
            row_dict["department"] = t.department
        t_rows.append(row_dict)
    t_df = pd.DataFrame(t_rows)
    edited_t = st.data_editor(
        t_df,
        num_rows="dynamic",
        width="stretch",
        key="editor_teachers",
        alt="Editable table of professors and their availability",
    )
    if st.button("Save professors", icon=":material/save:", key="save_teachers"):
        try:
            ds.teachers = [
                Teacher(
                    id=str(row["id"]).strip(),
                    name=str(row["name"]).strip(),
                    department=str(row.get("department", "General")).strip(),
                    unavailable_slots=parse_slot_list(row.get("unavailable_slots", "")),
                    preferred_slots=parse_slot_list(row.get("preferred_slots", "")),
                )
                for _, row in edited_t.iterrows()
                if str(row.get("id", "")).strip()
            ]
            st.session_state["solutions"] = {}
            st.success("Professors updated.", icon=":material/check_circle:")
        except Exception as exc:
            st.error(f"Could not save professors: {exc}", title="Validation error")

with tab_rooms:
    r_df = pd.DataFrame([r.model_dump() for r in ds.classrooms])
    edited_r = st.data_editor(
        r_df,
        num_rows="dynamic",
        width="stretch",
        key="editor_rooms",
        alt="Editable table of classrooms, capacities, and room types",
    )
    if st.button("Save classrooms", icon=":material/save:", key="save_rooms"):
        try:
            ds.classrooms = [
                Classroom(
                    id=str(row["id"]).strip(),
                    name=str(row["name"]).strip(),
                    capacity=int(row["capacity"]),
                    room_type=str(row["room_type"]).strip(),
                )
                for _, row in edited_r.iterrows()
                if str(row.get("id", "")).strip()
            ]
            st.session_state["solutions"] = {}
            st.success("Classrooms updated.", icon=":material/check_circle:")
        except Exception as exc:
            st.error(f"Could not save classrooms: {exc}", title="Validation error")

with tab_groups:
    g_rows = [
        (
            {k: v for k, v in g.model_dump().items() if k != "department"}
            if is_simple
            else g.model_dump()
        )
        for g in ds.student_groups
    ]
    g_df = pd.DataFrame(g_rows)
    edited_g = st.data_editor(
        g_df,
        num_rows="dynamic",
        width="stretch",
        key="editor_groups",
        alt="Editable table of student groups and headcounts",
    )
    if st.button("Save student groups", icon=":material/save:", key="save_groups"):
        try:
            ds.student_groups = [
                StudentGroup(
                    id=str(row["id"]).strip(),
                    name=str(row["name"]).strip(),
                    department=str(row.get("department", "General")).strip(),
                    semester=int(row.get("semester", 1)),
                    student_count=int(row["student_count"]),
                )
                for _, row in edited_g.iterrows()
                if str(row.get("id", "")).strip()
            ]
            st.session_state["solutions"] = {}
            st.success("Student groups updated.", icon=":material/check_circle:")
        except Exception as exc:
            st.error(f"Could not save student groups: {exc}", title="Validation error")

with tab_subjects:
    s_rows = [
        (
            {k: v for k, v in s.model_dump().items() if k != "department"}
            if is_simple
            else s.model_dump()
        )
        for s in ds.subjects
    ]
    s_df = pd.DataFrame(s_rows)
    edited_s = st.data_editor(
        s_df,
        num_rows="dynamic",
        width="stretch",
        key="editor_subjects",
        alt="Editable table of subjects, weekly sessions, and room types",
    )
    if st.button("Save subjects", icon=":material/save:", key="save_subjects"):
        try:
            ds.subjects = [
                Subject(
                    id=str(row["id"]).strip(),
                    name=str(row["name"]).strip(),
                    department=str(row.get("department", "General")).strip(),
                    weekly_sessions=int(row["weekly_sessions"]),
                    session_duration=int(row["session_duration"]),
                    room_type=str(row["room_type"]).strip(),
                )
                for _, row in edited_s.iterrows()
                if str(row.get("id", "")).strip()
            ]
            st.session_state["solutions"] = {}
            st.success("Subjects updated.", icon=":material/check_circle:")
        except Exception as exc:
            st.error(f"Could not save subjects: {exc}", title="Validation error")

with tab_assign:
    st.caption(
        "Optional `fixed_slots`: semicolon-separated `day_idx:period_idx:room_id` "
        "(e.g., `0:0:R101` fixes the first session to Monday Period 1 in R101)."
    )
    a_df = pd.DataFrame(
        [
            {
                "id": a.id,
                "teacher_id": a.teacher_id,
                "subject_id": a.subject_id,
                "group_id": a.group_id,
                "fixed_slots": ";".join(f"{d}:{p}:{r}" for d, p, r in a.fixed_slots),
            }
            for a in ds.assignments
        ]
    )
    edited_a = st.data_editor(
        a_df,
        num_rows="dynamic",
        width="stretch",
        key="editor_assign",
        alt="Editable table of teaching assignments and optional fixed slots",
    )
    if st.button("Save assignments", icon=":material/save:", key="save_assign"):
        try:
            ds.assignments = [
                TeachingAssignment(
                    id=str(row["id"]).strip(),
                    teacher_id=str(row["teacher_id"]).strip(),
                    subject_id=str(row["subject_id"]).strip(),
                    group_id=str(row["group_id"]).strip(),
                    fixed_slots=parse_fixed_slots(row.get("fixed_slots", "")),
                )
                for _, row in edited_a.iterrows()
                if str(row.get("id", "")).strip()
            ]
            st.session_state["solutions"] = {}
            st.success("Teaching assignments updated.", icon=":material/check_circle:")
        except Exception as exc:
            st.error(f"Could not save assignments: {exc}", title="Validation error")

with tab_time:
    tc = ds.time_config
    days_str = st.text_input(
        "Working days (comma-separated)",
        value=", ".join(tc.days),
        help="Example: Mon, Tue, Wed, Thu, Fri, Sat",
    )
    c_p1, c_p2 = st.columns(2)
    ppd = int(
        c_p1.number_input(
            "Total periods per day (including breaks)",
            min_value=1,
            max_value=14,
            value=tc.periods_per_day,
            step=1,
        )
    )
    breaks_str = c_p2.text_input(
        "Break / lunch period indices (0-indexed, comma-separated)",
        value=", ".join(str(b) for b in tc.break_periods),
        help="Example: 3 means the 4th period is Lunch/Break",
    )
    labels_str = st.text_area(
        "Period time labels (one per line)",
        value="\n".join(tc.period_labels),
        height=160,
    )
    if st.button("Save time schedule", icon=":material/schedule:", key="save_time"):
        try:
            days = [d.strip() for d in days_str.split(",") if d.strip()]
            if not days:
                raise ValueError("At least one working day is required.")
            break_periods = [int(b.strip()) for b in breaks_str.split(",") if b.strip()]
            if any(b < 0 or b >= ppd for b in break_periods):
                raise ValueError(f"Break indices must be between 0 and {ppd - 1}.")
            labels = [ln.strip() for ln in labels_str.splitlines() if ln.strip()]
            ds.time_config = TimeSlotConfig(
                days=days,
                periods_per_day=ppd,
                period_labels=labels,
                break_periods=break_periods,
            )
            st.session_state["solutions"] = {}
            st.success("Bell schedule & breaks updated.", icon=":material/check_circle:")
        except Exception as exc:
            st.error(f"Invalid time configuration: {exc}", title="Validation error")

with tab_io:
    st.subheader("Save or restore school configuration (JSON)", anchor=False)
    j1, j2 = st.columns(2, vertical_alignment="bottom")
    j1.download_button(
        "Download current config (.json)",
        data=ds.model_dump_json(indent=2).encode("utf-8"),
        file_name="scheduleai_config.json",
        mime="application/json",
        icon=":material/download:",
        width="stretch",
    )
    uploaded_json = j2.file_uploader("Upload saved config (.json)", type=["json"], key="json_upload")
    if uploaded_json is not None and st.button("Load JSON config", icon=":material/upload:", width="stretch"):
        try:
            raw = json.loads(uploaded_json.getvalue().decode("utf-8"))
            st.session_state["dataset"] = ProblemDataset.model_validate(raw)
            st.session_state["solutions"] = {}
            st.session_state["validations"] = {}
            st.session_state["active_algorithm"] = None
            st.success("Configuration restored from JSON.", icon=":material/check_circle:")
        except Exception as exc:
            st.error(f"Invalid JSON configuration: {exc}", title="Invalid JSON")

    st.divider()
    st.subheader("Import from 5 CSV files", anchor=False)
    c1, c2 = st.columns(2)
    f_teachers = c1.file_uploader("Teachers CSV (`id,name,...`)", type=["csv"], key="csv_t")
    f_rooms = c2.file_uploader("Classrooms CSV (`id,name,capacity,room_type`)", type=["csv"], key="csv_r")
    f_groups = c1.file_uploader("Student groups CSV (`id,name,student_count,...`)", type=["csv"], key="csv_g")
    f_subjects = c2.file_uploader(
        "Subjects CSV (`id,name,weekly_sessions,session_duration,room_type`)", type=["csv"], key="csv_s"
    )
    f_assign = st.file_uploader(
        "Teaching assignments CSV (`id,teacher_id,subject_id,group_id`)", type=["csv"], key="csv_a"
    )
    if st.button("Import CSV dataset", icon=":material/upload_file:", type="primary"):
        if not all([f_teachers, f_rooms, f_groups, f_subjects, f_assign]):
            st.error("Please upload all 5 CSV files before importing.", title="Missing files")
        else:
            try:
                loaded = load_from_csv_frames(
                    pd.read_csv(f_teachers),
                    pd.read_csv(f_rooms),
                    pd.read_csv(f_groups),
                    pd.read_csv(f_subjects),
                    pd.read_csv(f_assign),
                )
                st.session_state["dataset"] = loaded
                st.session_state["solutions"] = {}
                st.session_state["validations"] = {}
                st.session_state["active_algorithm"] = None
                st.success("Custom CSV dataset imported successfully!", icon=":material/check_circle:")
            except Exception as exc:
                st.error(f"CSV validation failed: {exc}", title="Invalid CSV")
