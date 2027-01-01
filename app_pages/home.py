"""Home page: project overview, instant demo loader, and complexity simulator."""

from __future__ import annotations

import math

import streamlit as st

from core.constraints import expand_sessions
from utils.data_loader import load_preset_dataset

st.title("ScheduleAI")
st.caption("You set the rules. Classical AI & mathematical optimization find the conflict-free schedule.")

with st.container(border=True):
    st.subheader("Try instant demo", anchor=False)
    st.markdown(
        "Load a validated synthetic university dataset in one click—no manual data entry required. "
        "Then head to **Generate** to run Greedy, CSP Backtracking, or OR-Tools CP-SAT."
    )
    c1, c2, c3 = st.columns(3)
    if c1.button("Load Small Demo (4 profs · 20 periods)", icon=":material/bolt:", width="stretch"):
        st.session_state["dataset"] = load_preset_dataset("Small")
        st.session_state["solutions"] = {}
        st.session_state["validations"] = {}
        st.session_state["active_algorithm"] = None
        st.success("Loaded Small University Demo.", icon=":material/check_circle:")
    if c2.button("Load Medium Demo (10 profs · 80 periods)", icon=":material/school:", width="stretch"):
        st.session_state["dataset"] = load_preset_dataset("Medium")
        st.session_state["solutions"] = {}
        st.session_state["validations"] = {}
        st.session_state["active_algorithm"] = None
        st.success("Loaded Medium University Demo.", icon=":material/check_circle:")
    if c3.button("Load Large Demo (20 profs · 160 periods)", icon=":material/apartment:", width="stretch"):
        st.session_state["dataset"] = load_preset_dataset("Large")
        st.session_state["solutions"] = {}
        st.session_state["validations"] = {}
        st.session_state["active_algorithm"] = None
        st.success("Loaded Large University Demo.", icon=":material/check_circle:")

ds = st.session_state["dataset"]

with st.container(border=True):
    st.subheader("Institution mode", anchor=False)
    mode_options = {
        "Simple (School / Single Dept)": "simple",
        "Multi-Department (Cross-Department)": "multi_department",
    }
    current_label = (
        "Simple (School / Single Dept)"
        if ds.institution_mode == "simple"
        else "Multi-Department (Cross-Department)"
    )
    chosen_mode_label = st.segmented_control(
        "Select scheduling mode",
        list(mode_options.keys()),
        default=current_label,
        help="Simple mode treats the institution as a single school/department without department fields. Multi-Department allows teachers to teach across departments.",
    )
    if chosen_mode_label and mode_options[chosen_mode_label] != ds.institution_mode:
        ds.institution_mode = mode_options[chosen_mode_label]
        st.rerun()

sessions = expand_sessions(ds)
total_periods = sum(s.duration for s in sessions)

st.subheader("Active dataset summary", anchor=False)
m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Professors", len(ds.teachers))
m2.metric("Classrooms", len(ds.classrooms))
m3.metric("Student groups", len(ds.student_groups))
m4.metric("Weekly sessions", len(sessions))
m5.metric("Teaching periods", total_periods)

st.subheader("Why timetabling is computationally hard", anchor=False)
with st.container(border=True):
    st.markdown(
        "Every lecture session $X_i$ must be assigned a time slot and a classroom. "
        "Before constraint pruning, the naive search space grows exponentially as $(T \\times R)^N$."
    )
    sc1, sc2, sc3 = st.columns(3)
    n_sessions = sc1.slider("Lecture sessions (N)", min_value=5, max_value=200, value=len(sessions), step=1)
    n_slots = sc2.slider(
        "Available time slots (T)",
        min_value=5,
        max_value=60,
        value=len(ds.time_config.all_teaching_slots()),
        step=1,
    )
    n_rooms = sc3.slider("Classrooms (R)", min_value=1, max_value=30, value=len(ds.classrooms), step=1)

    choices_per_lecture = n_slots * n_rooms
    log10_space = n_sessions * math.log10(max(1, choices_per_lecture))
    exp_part = int(math.floor(log10_space))
    mantissa = 10 ** (log10_space - exp_part)

    k1, k2 = st.columns(2)
    k1.metric("Choices per lecture (T × R)", f"{choices_per_lecture:,}")
    k2.metric("Naive search-space upper bound", f"{mantissa:.2f} × 10^{exp_part}")
    st.caption(
        "This upper bound includes invalid assignments before domain pruning, forward checking, "
        "and CP-SAT propagation are applied."
    )
