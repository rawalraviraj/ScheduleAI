"""Headless Streamlit AppTest smoke and flow tests across all 5 pages."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_home_and_instant_demo() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=15)
    at.run()
    assert not at.exception
    assert at.title[0].value == "ScheduleAI"

    # Click Medium Demo button
    at.button[1].click().run()
    assert not at.exception
    assert at.session_state["dataset"].name == "Medium University Demo"


def test_all_pages_render_without_error() -> None:
    for page_path in [
        "app_pages/home.py",
        "app_pages/configure.py",
        "app_pages/constraints.py",
        "app_pages/generate.py",
        "app_pages/how_it_works.py",
    ]:
        at = AppTest.from_file(APP_PATH, default_timeout=15)
        at.run()
        assert not at.exception, f"Entrypoint failed before {page_path}: {at.exception}"

        at.switch_page(page_path).run()
        assert not at.exception, f"Page {page_path} raised exception: {at.exception}"


def test_generate_page_runs_cp_sat_end_to_end() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=20)
    at.run()
    at.switch_page("app_pages/generate.py").run()
    assert not at.exception

    gen_btn = next(b for b in at.button if "Generate schedule" in b.label)
    gen_btn.click().run()
    assert not at.exception
    assert "OR-Tools CP-SAT" in at.session_state["solutions"]
    val = at.session_state["validations"]["OR-Tools CP-SAT"]
    assert val.is_valid
    assert val.sessions_scheduled == val.total_sessions
