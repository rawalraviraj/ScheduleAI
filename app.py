"""ScheduleAI — Main Streamlit entrypoint using st.navigation."""

from __future__ import annotations

import streamlit as st

from core.constraints import expand_sessions
from core.models import SoftConstraintWeights
from utils.data_loader import load_preset_dataset

st.set_page_config(
    page_title="ScheduleAI — Intelligent Academic Timetabling",
    page_icon=":material/calendar_month:",
    layout="wide",
)

# Centralized session state initialization
if "dataset" not in st.session_state:
    st.session_state["dataset"] = load_preset_dataset("Small")
if "weights" not in st.session_state:
    st.session_state["weights"] = SoftConstraintWeights()
if "solutions" not in st.session_state:
    st.session_state["solutions"] = {}
if "validations" not in st.session_state:
    st.session_state["validations"] = {}
if "active_algorithm" not in st.session_state:
    st.session_state["active_algorithm"] = None

pages = [
    st.Page("app_pages/home.py", title="Home", icon=":material/home:", default=True),
    st.Page("app_pages/configure.py", title="Configure", icon=":material/tune:"),
    st.Page("app_pages/constraints.py", title="Constraints", icon=":material/rule:"),
    st.Page("app_pages/generate.py", title="Generate", icon=":material/play_arrow:"),
    st.Page("app_pages/how_it_works.py", title="How AI works", icon=":material/psychology:"),
]

pg = st.navigation(pages)

with st.sidebar:
    ds = st.session_state["dataset"]
    sessions = expand_sessions(ds)
    st.caption("Active dataset")
    st.markdown(f"**{ds.name}**")
    mode_label = (
        "Simple (School / Single Dept)"
        if ds.institution_mode == "simple"
        else "Multi-Department (Cross-Dept)"
    )
    st.caption(f"Mode: {mode_label}")
    st.caption(
        f"{len(ds.teachers)} teachers · {len(ds.student_groups)} groups · "
        f"{len(ds.classrooms)} rooms · {len(sessions)} sessions/wk"
    )
    if st.session_state["active_algorithm"]:
        st.caption(f"Last solver: {st.session_state['active_algorithm']}")

pg.run()
