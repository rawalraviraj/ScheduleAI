# ScheduleAI — Phase-Wise Development Tracker

## Overall Progress

- [x] **Phase 01**: Core Scheduling System (Models, Constraints, Validator, Datasets, Greedy)
- [x] **Phase 02**: Classical AI Algorithms (Backtracking + MRV + LCV + Forward Checking + Trace)
- [x] **Phase 03**: Production Optimization (Google OR-Tools CP-SAT + Soft Constraints)
- [x] **Phase 04**: Streamlit Application (Core UI, Instant Demo, Timetable Views, Exports, How AI Works)
- [ ] **Phase 05**: Interactive Challenges (Break My Scheduler, Human vs AI, Emergency Rescheduling)
- [ ] **Phase 06**: Advanced Research Features (Genetic Algorithm, Statistical Benchmarking, Analytics)
- [ ] **Phase 07**: Testing, Documentation & Deployment Readiness

---

## Phase 01 — Core Scheduling System

- [x] Install `ortools`, `plotly`, `pydantic`, `openpyxl`, `pytest` into `.venv`
- [x] `requirements.txt`, `.gitignore`, `.streamlit/config.toml`, `PHASE_PLAN.md`
- [x] `core/models.py`: Pydantic v2 data models
- [x] `core/constraints.py`: Variable expansion, domain precomputation & pre-solve infeasibility analyzer
- [x] `core/fitness.py`: Weighted soft-constraint penalty $P = \sum w_i S_i$
- [x] `core/validator.py`: Independent validator for all 10 hard constraints + utilization metrics
- [x] `data/small_demo.json`, `data/medium_demo.json`, `data/large_demo.json`
- [x] `utils/data_loader.py`: JSON preset loader + CSV parser/validator
- [x] `algorithms/base_solver.py` & `algorithms/greedy.py`: Base solver + Greedy baseline
- [x] `tests/test_constraints.py` & `tests/test_validator.py`: Core unit tests

---

## Phase 02 — Classical AI Algorithms

- [x] `algorithms/backtracking.py` (MRV, LCV, Forward Checking, real `SearchTraceEvent` logging)
- [x] `tests/test_algorithms.py` (Backtracking & Greedy verification)

---

## Phase 03 — Production Optimization (OR-Tools CP-SAT)

- [x] `algorithms/cp_sat.py` (Binary decision variables, hard constraints, linearized soft-constraint objective)
- [x] Verify all 3 preset datasets solve with 0 hard violations under CP-SAT

---

## Phase 04 — Streamlit Application (Core UI)

- [x] `app.py` (`st.navigation` + `st.Page` + session state)
- [x] `app_pages/home.py` (Hero + Try Instant Demo + complexity simulator)
- [x] `app_pages/configure.py` (Entity editors + CSV upload/templates)
- [x] `app_pages/constraints.py` (Hard constraints + 0–10 soft constraint sliders)
- [x] `utils/export.py` (CSV & formatted Excel export)
- [x] `utils/visualization.py` (Timetable grid builders)
- [x] `app_pages/generate.py` (Solver runner, multi-view timetable, lecture click `st.dialog`, exports)
- [x] `app_pages/how_it_works.py` (CSP theory, real Backtracking trace viewer, CP-SAT stats)

---

## Phase 05 — Interactive Challenges

- [ ] `core/rescheduler.py` (Minimal-perturbation rescheduling $\min(P + \lambda N_{\text{changed}})$)
- [ ] `app_pages/challenges.py` (Challenge A: Break My Scheduler, Challenge B: Human vs AI, Challenge C: Emergency Rescheduling)
- [ ] Rescheduler unit tests

---

## Phase 06 — Advanced Research Features

- [ ] `algorithms/genetic.py` (Configurable GA with convergence history)
- [ ] `utils/benchmarking.py` (Multi-dataset, multi-seed statistical evaluation)
- [ ] `utils/visualization.py` (Plotly convergence, box plots, scalability charts)
- [ ] `app_pages/analytics.py` (Live metrics + algorithm comparison + statistical benchmarking)

---

## Phase 07 — Testing, Documentation & Deployment Readiness

- [ ] Edge-case test suite (remaining Challenge/Rescheduler scenarios from Phase 05)
- [x] Streamlit `AppTest` smoke & end-to-end tests (`tests/test_ui.py` across all 5 pages)
- [x] `README.md` (Architecture, CSP math, usage, Streamlit Community Cloud deployment)
- [x] Full `pytest -v` pass (16/16 passed) for Production Core Release (Phases 01–04)
