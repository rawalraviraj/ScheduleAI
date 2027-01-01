"""How AI Works page: CSP formulation, real Backtracking trace, and CP-SAT stats."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from algorithms.backtracking import BacktrackingCSPSolver
from core.models import TimetableSolution
from utils.data_loader import load_preset_dataset

st.title("How AI works")
st.caption("Classical Artificial Intelligence, Constraint Satisfaction Problems, and Mathematical Optimization.")

with st.container(border=True):
    st.subheader("1. Constraint Satisfaction Problem (CSP)", anchor=False)
    st.latex(r"\text{CSP} = (X, D, C)")
    st.markdown(
        "- **Variables ($X$):** Individual lecture and laboratory sessions $X = \\{X_1, X_2, \\ldots, X_n\\}$.\n"
        "- **Domains ($D$):** Valid `(day, start_period, room)` tuples after unary pruning (capacity, room type, teacher availability, break periods).\n"
        "- **Constraints ($C$):** Binary/n-ary no-overlap rules across professors, student groups, and classrooms, plus weighted soft preferences $\\min \\sum w_i S_i$."
    )

with st.container(border=True):
    st.subheader("2. Backtracking + MRV + LCV + Forward Checking", anchor=False)
    st.markdown(
        "- **MRV (Minimum Remaining Values):** Always branches on the unscheduled session with the fewest valid slots left—detecting dead ends early.\n"
        "- **LCV (Least Constraining Value):** Tries slots that eliminate the fewest options for neighboring sessions first.\n"
        "- **Forward Checking:** Immediately prunes conflicting `(day, period, room)` values from unassigned neighbors and backtracks the moment any neighbor's domain becomes empty."
    )

    st.markdown("#### Live solver trace (real algorithm events)")
    bt_sol: TimetableSolution | None = st.session_state["solutions"].get("Backtracking CSP (MRV+LCV+FC)")
    if st.button("Run traced Backtracking on Small Demo", icon=":material/troubleshoot:"):
        small_ds = load_preset_dataset("Small")
        bt_sol = BacktrackingCSPSolver(max_trace_events=150).solve(small_ds, time_limit_s=10.0)
        st.session_state["traced_bt_demo"] = bt_sol

    display_sol = bt_sol or st.session_state.get("traced_bt_demo")
    if display_sol and display_sol.metrics.search_trace:
        trace_df = pd.DataFrame([ev.model_dump() for ev in display_sol.metrics.search_trace])
        st.dataframe(
            trace_df,
            hide_index=True,
            width="stretch",
            alt="Step-by-step search trace recorded by the custom Backtracking CSP solver",
        )
    else:
        st.info(
            "Run **Backtracking CSP** on the Generate page or click the button above to inspect a real search trace.",
            icon=":material/info:",
        )

with st.container(border=True):
    st.subheader("3. Google OR-Tools CP-SAT", anchor=False)
    st.markdown(
        "CP-SAT models each session as an `IntervalVar` with optional room intervals, enforces `AddNoOverlap` "
        "across teachers, student groups, and rooms, and minimizes linearized soft-constraint penalties."
    )
    cp_sol: TimetableSolution | None = st.session_state["solutions"].get("OR-Tools CP-SAT")
    if cp_sol:
        info = cp_sol.metrics.solver_info
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("CP-SAT status", str(info.get("cp_sat_status", cp_sol.metrics.status)))
        c2.metric("Branches", f"{cp_sol.metrics.nodes_explored:,}")
        c3.metric("Conflicts", f"{cp_sol.metrics.backtracks:,}")
        c4.metric(
            "Optimality gap",
            f"{cp_sol.metrics.optimality_gap:.2f}%" if cp_sol.metrics.optimality_gap is not None else "N/A",
        )
    else:
        st.caption("Run **OR-Tools CP-SAT** on the Generate page to see its live solver statistics here.")
