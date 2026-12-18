from tools.hr_pm_tools import (
    get_employee_attendance,
    get_expired_deadline_projects,
    get_project_details_and_working,
)


def test_tools_callable_structure():
    att = get_employee_attendance(employee_id="001", name="Ahmad")
    assert isinstance(att, dict)

    proj = get_project_details_and_working("mining")
    assert isinstance(proj, dict)

    expired = get_expired_deadline_projects("2026-12-14")
    assert "expired_count" in expired and "projects" in expired