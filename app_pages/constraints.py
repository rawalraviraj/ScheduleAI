"""Constraints page: hard-constraint overview, feasibility pre-check, and soft preference weights."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.constraints import analyze_infeasibility
from core.models import SoftConstraintWeights

st.title("Scheduling constraints & preferences")
st.caption("Mandatory hard constraints must always hold; soft preferences shape timetable quality.")

ds = st.session_state["dataset"]
weights: SoftConstraintWeights = st.session_state["weights"]

st.subheader("Pre-solve feasibility check", anchor=False)
reasons = analyze_infeasibility(ds)
if reasons:
    for r in reasons:
        st.error(r, icon=":material/error:")
else:
    st.success(
        "No obvious mathematical or capacity contradictions detected in the active dataset.",
        icon=":material/verified:",
    )

col_hard, col_soft = st.columns([1, 1], gap="large")

with col_hard:
    with st.container(border=True):
        st.subheader("Hard constraints (mandatory)", anchor=False)
        hard_rows = [
            ("Professor conflict", "A professor cannot teach two classes simultaneously."),
            ("Student conflict", "A student group cannot attend two lectures simultaneously."),
            ("Classroom conflict", "Two classes cannot occupy the same room simultaneously."),
            ("Room capacity", "Room capacity must be >= student group size."),
            ("Room type", "Practical sessions must use matching laboratories."),
            ("Teacher availability", "Respect professor unavailable time slots."),
            ("Weekly requirements", "Every subject receives all required weekly sessions."),
            ("Break periods", "Lectures cannot overlap mandatory lunch/break periods."),
            ("Session duration", "Multi-period labs occupy consecutive periods."),
            ("Fixed sessions", "Pre-assigned sessions remain in their fixed slots."),
        ]
        st.dataframe(
            pd.DataFrame(hard_rows, columns=["Constraint", "Rule"]),
            hide_index=True,
            width="stretch",
            alt="Table of 10 mandatory hard scheduling constraints",
        )

with col_soft:
    with st.container(border=True):
        st.subheader("Soft constraints (preferences: 0–10)", anchor=False)
        w_sgap = st.slider("Minimize student idle gaps", 0, 10, weights.minimize_student_gaps)
        w_pgap = st.slider("Minimize professor idle gaps", 0, 10, weights.minimize_professor_gaps)
        w_bal = st.slider("Balance daily workload", 0, 10, weights.balance_daily_workload)
        w_early = st.slider("Avoid early lectures (first period)", 0, 10, weights.avoid_early_lectures)
        w_late = st.slider("Avoid late lectures (last period)", 0, 10, weights.avoid_late_lectures)
        w_dist = st.slider("Distribute subjects across days", 0, 10, weights.distribute_subjects)
        w_room = st.slider("Minimize room changes", 0, 10, weights.minimize_room_changes)
        w_pref = st.slider("Respect professor preferred slots & rooms", 0, 10, weights.respect_preferred_slots)

        b1, b2 = st.columns(2)
        if b1.button("Apply preferences", type="primary", icon=":material/check:", width="stretch"):
            st.session_state["weights"] = SoftConstraintWeights(
                minimize_student_gaps=w_sgap,
                minimize_professor_gaps=w_pgap,
                balance_daily_workload=w_bal,
                avoid_early_lectures=w_early,
                avoid_late_lectures=w_late,
                distribute_subjects=w_dist,
                minimize_room_changes=w_room,
                respect_preferred_slots=w_pref,
            )
            st.success("Soft constraint weights saved.", icon=":material/check_circle:")
        if b2.button("Reset defaults", icon=":material/restart_alt:", width="stretch"):
            st.session_state["weights"] = SoftConstraintWeights()
            st.rerun()
