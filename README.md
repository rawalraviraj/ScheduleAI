# ScheduleAI — Intelligent Academic Timetable Optimization System

> **You set the rules. Classical AI & mathematical optimization find the conflict-free schedule.**

ScheduleAI models academic timetabling as a **Constraint Satisfaction Problem (CSP)** $\text{CSP} = (X, D, C)$ and solves it using classical AI search and constraint programming—no LLMs or external AI APIs required.

---

## Key Features

- **One-Click Instant Demos:** Pre-validated **Small** (4 profs, 2 groups, 3 rooms), **Medium** (10 profs, 4 groups, 6 rooms, 80 periods/wk), and **Large** (20 profs, 8 groups, 12 rooms, 160 periods/wk) university datasets.
- **Full School Configuration:** Edit Professors (with unavailable & preferred slots), Classrooms (capacity & Lecture/Lab types), Student Groups, Subjects (1- or 2-period consecutive labs), Teaching Assignments (including fixed slots), and custom Bell Schedules & Lunch Breaks.
- **Save / Load & CSV Import:** Download or restore your complete school configuration as `.json`, or import 5 CSV tables.
- **10 Hard Constraints + 8 Configurable Soft Preferences:** Adjust 0–10 preference weights (student/professor idle gaps, daily workload balance, early/late lectures, subject distribution, room changes, preferred slots).
- **Three Scheduling Solvers:**
  - **Google OR-Tools CP-SAT** (`IntervalVar` + `AddNoOverlap` + linearized soft-constraint optimization)
  - **Custom Backtracking CSP** (MRV + Degree tie-breaker + LCV + Forward Checking + real step-by-step search trace)
  - **Greedy Constructive Baseline**
- **Independent Schedule Validator:** Independently audits every generated timetable against all 10 hard constraints before presenting it as conflict-free.
- **Multi-View Timetable & Exports:** Switch between Student Group, Professor, Classroom, and Department views, inspect lecture details, and export to **CSV** or multi-sheet **Excel (`.xlsx`)**.

---

## Project Structure

```text
ScheduleAI/
├── app.py                   # Streamlit entrypoint (st.navigation)
├── app_pages/               # Home, Configure, Constraints, Generate, How AI Works
├── algorithms/              # Greedy, Backtracking (MRV+LCV+FC), OR-Tools CP-SAT
├── core/                    # Pydantic models, constraints, fitness, independent validator
├── data/                    # small_demo.json, medium_demo.json, large_demo.json
├── utils/                   # Data loader, CSV/Excel exporter, timetable grid builder
├── tests/                   # Pytest unit tests + Streamlit AppTest UI tests
├── .streamlit/config.toml   # Theme & server configuration
└── requirements.txt
```

---

## Local Setup & Running

```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run automated tests
pytest -v

# 3. Launch the Streamlit app
streamlit run app.py
```

---

## Deployment (Streamlit Community Cloud)

1. Push this repository to GitHub.
2. In [Streamlit Community Cloud](https://share.streamlit.io/), create a new app pointing to `app.py` on your branch.
3. `requirements.txt` and `.streamlit/config.toml` are already configured for headless deployment.
