"""Phase 3 Verification Suite: Projects, Holidays, Leave Balances/Requests, Timesheets, Approvals, and Dashboard Summary."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Dict

from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
import pytest

from app.core.config import get_settings
from app.core.license import generate_ed25519_keypair, sign_license_key
from app.core.rate_limit import login_rate_limiter
from app.core.security import refresh_token_store
from app.db.session import build_async_engine, reset_db_state
from app.main import create_app


@pytest.mark.asyncio
async def test_phase3_domain_workflows_and_validation_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    login_rate_limiter.clear()
    refresh_token_store.clear()

    private_pem, public_pem = generate_ed25519_keypair()
    db_file = tmp_path / "timemap_phase3_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("MEDHAVAT_LICENSE_PUBLIC_KEY", public_pem.replace("\n", "\\n"))
    monkeypatch.setenv("APP_URL", "https://localhost:8080")
    monkeypatch.setenv("JWT_SECRET_KEY", "d" * 64)
    monkeypatch.setenv("CSRF_SECRET_KEY", "e" * 64)
    get_settings.cache_clear()

    engine = build_async_engine(db_url)
    reset_db_state(engine)

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sync_conn: (
                alembic_cfg.attributes.__setitem__("connection", sync_conn),
                command.upgrade(alembic_cfg, "head"),
            )
        )

    app = create_app()
    transport = ASGITransport(app=app)

    license_key = sign_license_key(
        private_key_pem=private_pem,
        client_id="medhavat-phase3",
        client_name="Vanguard Consulting Pvt Ltd",
        max_users=10,
        expires_at=datetime.now(timezone.utc) + timedelta(days=365),
        allowed_domain_or_localhost="localhost",
        prefixed=True,
    )

    # Choose a future fortnight Week-1 Monday aligned to FORTNIGHT_EPOCH_MONDAY (2024-01-01)
    today = datetime.now(timezone.utc).date()
    days_until_next_monday = (7 - today.weekday()) % 7 or 7
    week1_monday = today + timedelta(days=days_until_next_monday + 14)
    if (((week1_monday - date(2024, 1, 1)).days // 7) % 2) != 0:
        week1_monday += timedelta(days=7)
    week2_monday = week1_monday + timedelta(days=7)

    mon = week1_monday
    tue = week1_monday + timedelta(days=1)
    wed = week1_monday + timedelta(days=2)  # We'll mark Wednesday as a Company Holiday!
    thu = week1_monday + timedelta(days=3)
    fri = week1_monday + timedelta(days=4)  # Employee will take APPROVED leave Thu..Sun (with Wed holiday!)
    sat = week1_monday + timedelta(days=5)
    sun = week1_monday + timedelta(days=6)

    async with AsyncClient(
        transport=transport, base_url="https://localhost:8080"
    ) as client:
        # 1. Setup system + Client Admin
        init_resp = await client.post(
            "/api/v1/setup/initialize",
            json={
                "license_key": license_key,
                "super_admin": {
                    "employee_code": "MDV-0001",
                    "full_name": "Medhavat Root",
                    "email": "root@medhavat.com",
                    "password": "RootPassword#2026",
                },
                "client_admin": {
                    "employee_code": "ADM-0001",
                    "full_name": "Kavita Rao",
                    "email": "kavita.admin@vanguard.com",
                    "password": "AdminPassword#2026",
                },
                "settings": {
                    "company_name": "Vanguard Consulting",
                    "cycle_type": "FORTNIGHT",
                    "daily_max_hours": "8.00",
                    "weekly_target_hours": "40.00",
                    "overtime_allowed": True,
                    "max_daily_hard_cap": "16.00",
                    "submission_deadline_day": "FRIDAY",
                },
            },
        )
        assert init_resp.status_code == 201, init_resp.text

        admin_login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "kavita.admin@vanguard.com",
                "password": "AdminPassword#2026",
            },
        )
        admin_headers = {
            "Authorization": f"Bearer {admin_login.json()['data']['access_token']}"
        }

        roles_resp = await client.get("/api/v1/roles", headers=admin_headers)
        roles_by_name: Dict[str, dict] = {
            r["name"]: r for r in roles_resp.json()["data"]
        }

        # Create Manager & Employee (reporting to Manager)
        mgr_resp = await client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "employee_code": "MGR-0001",
                "full_name": "Vikram Joshi",
                "email": "vikram.mgr@vanguard.com",
                "password": "ManagerPassword#2026",
                "role_id": roles_by_name["Manager"]["id"],
                "annual_leave_days": "15.0",
            },
        )
        assert mgr_resp.status_code == 201
        manager_id = mgr_resp.json()["data"]["id"]

        emp_resp = await client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "employee_code": "EMP-0001",
                "full_name": "Ananya Sharma",
                "email": "ananya.emp@vanguard.com",
                "password": "EmployeePassword#2026",
                "role_id": roles_by_name["Employee"]["id"],
                "manager_id": manager_id,
                "annual_leave_days": "5.0",
                "casual_leave_days": "3.0",
                "sick_leave_days": "4.0",
            },
        )
        assert emp_resp.status_code == 201
        employee_id = emp_resp.json()["data"]["id"]

        # Ensure leave balance exists for `mon.year` (in case next fortnight crossed a year boundary)
        await client.patch(
            f"/api/v1/leaves/balances/{employee_id}",
            headers=admin_headers,
            json={
                "year": mon.year,
                "annual_days": "5.0",
                "casual_days": "3.0",
                "sick_days": "4.0",
            },
        )

        mgr_login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "vikram.mgr@vanguard.com",
                "password": "ManagerPassword#2026",
            },
        )
        mgr_headers = {
            "Authorization": f"Bearer {mgr_login.json()['data']['access_token']}"
        }

        emp_login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "ananya.emp@vanguard.com",
                "password": "EmployeePassword#2026",
            },
        )
        emp_headers = {
            "Authorization": f"Bearer {emp_login.json()['data']['access_token']}"
        }

        # 2. Projects & Assignments
        p_atlas = await client.post(
            "/api/v1/projects",
            headers=admin_headers,
            json={
                "code": "atlas",
                "name": "Project Atlas",
                "client_name": "Global FinCorp",
                "is_billable": True,
            },
        )
        assert p_atlas.status_code == 201
        atlas_id = p_atlas.json()["data"]["id"]

        p_bench = await client.post(
            "/api/v1/projects",
            headers=admin_headers,
            json={
                "code": "BENCH",
                "name": "Internal Bench & R&D",
                "is_billable": False,
            },
        )
        assert p_bench.status_code == 201
        bench_id = p_bench.json()["data"]["id"]

        p_unassigned = await client.post(
            "/api/v1/projects",
            headers=admin_headers,
            json={
                "code": "SECRET",
                "name": "Unassigned Project",
                "is_billable": True,
            },
        )
        unassigned_proj_id = p_unassigned.json()["data"]["id"]

        for pid in (atlas_id, bench_id):
            assign_resp = await client.post(
                f"/api/v1/projects/{pid}/assignments",
                headers=admin_headers,
                json={"user_ids": [employee_id]},
            )
            assert assign_resp.status_code == 200

        # 3. Holidays CRUD (Create + Duplicate check + Delete temp holiday)
        hol_resp = await client.post(
            "/api/v1/holidays",
            headers=admin_headers,
            json={
                "holiday_date": wed.isoformat(),
                "name": "Founders Day",
                "is_optional": False,
            },
        )
        assert hol_resp.status_code == 201

        dup_hol = await client.post(
            "/api/v1/holidays",
            headers=admin_headers,
            json={
                "holiday_date": wed.isoformat(),
                "name": "Duplicate Holiday",
                "is_optional": False,
            },
        )
        assert dup_hol.status_code == 409
        assert dup_hol.json()["detail"]["code"] == "HOLIDAY_DATE_EXISTS"

        temp_hol = await client.post(
            "/api/v1/holidays",
            headers=admin_headers,
            json={
                "holiday_date": (week2_monday + timedelta(days=4)).isoformat(),
                "name": "Temp Optional Holiday",
                "is_optional": True,
            },
        )
        temp_hol_id = temp_hol.json()["data"]["id"]
        del_hol = await client.delete(
            f"/api/v1/holidays/{temp_hol_id}", headers=admin_headers
        )
        assert del_hol.status_code == 200

        # 4. Leave Requests & Validation Errors
        # 4a. Pure weekend range -> 422 LEAVE_ZERO_WORKING_DAYS
        zero_days_resp = await client.post(
            "/api/v1/leaves/requests",
            headers=emp_headers,
            json={
                "leave_type": "ANNUAL",
                "start_date": sat.isoformat(),
                "end_date": sun.isoformat(),
                "reason": "Weekend trip test",
            },
        )
        assert zero_days_resp.status_code == 422
        assert zero_days_resp.json()["detail"]["code"] == "LEAVE_ZERO_WORKING_DAYS"

        # 4b. Exceeding Annual balance (5.0 available; requesting 6 working days across Week 2 + following week) -> 422
        over_bal_resp = await client.post(
            "/api/v1/leaves/requests",
            headers=emp_headers,
            json={
                "leave_type": "ANNUAL",
                "start_date": week2_monday.isoformat(),
                "end_date": (week2_monday + timedelta(days=7)).isoformat(),
                "reason": "Long vacation exceeding annual entitlement",
            },
        )
        assert over_bal_resp.status_code == 422
        assert over_bal_resp.json()["detail"]["code"] == "LEAVE_INSUFFICIENT_BALANCE"

        # 4c. Leave spanning Wed (Founders Day Holiday) .. Sun (Sat/Sun weekend):
        #     Only Thu & Fri are working days -> total_days MUST equal 2.0!
        valid_leave_resp = await client.post(
            "/api/v1/leaves/requests",
            headers=emp_headers,
            json={
                "leave_type": "ANNUAL",
                "start_date": wed.isoformat(),
                "end_date": sun.isoformat(),
                "reason": "Family event out of town",
            },
        )
        assert valid_leave_resp.status_code == 201, valid_leave_resp.text
        leave_req_data = valid_leave_resp.json()["data"]
        leave_req_id = leave_req_data["id"]
        assert Decimal(leave_req_data["total_days"]) == Decimal("2.0")

        # 4d. Overlapping leave request rejected with 409 LEAVE_OVERLAPPING_REQUEST
        overlap_resp = await client.post(
            "/api/v1/leaves/requests",
            headers=emp_headers,
            json={
                "leave_type": "CASUAL",
                "start_date": thu.isoformat(),
                "end_date": fri.isoformat(),
                "reason": "Overlapping casual leave",
            },
        )
        assert overlap_resp.status_code == 409
        assert overlap_resp.json()["detail"]["code"] == "LEAVE_OVERLAPPING_REQUEST"

        # 4e. Manager approves leave -> Annual balance drops from 5.0 to 3.0!
        approve_leave_resp = await client.patch(
            f"/api/v1/leaves/requests/{leave_req_id}/review",
            headers=mgr_headers,
            json={"status": "APPROVED"},
        )
        assert approve_leave_resp.status_code == 200
        assert approve_leave_resp.json()["data"]["status"] == "APPROVED"

        bal_after = await client.get(
            f"/api/v1/leaves/balances?year={mon.year}", headers=emp_headers
        )
        assert bal_after.status_code == 200
        assert Decimal(bal_after.json()["data"]["annual_days"]) == Decimal("3.0")
        assert Decimal(bal_after.json()["data"]["total_days"]) == Decimal("10.0")

        # 5. Weekly / Fortnightly Timesheet Grid & Validation Rules
        ts_init = await client.get(
            f"/api/v1/timesheets?week_start={mon.isoformat()}",
            headers=emp_headers,
        )
        assert ts_init.status_code == 200
        ts_grid = ts_init.json()["data"]
        timesheet_id = ts_grid["id"]
        assert len(ts_grid["rows"]) == 2
        assert set(ts_grid["approved_leave_dates"]) == {
            thu.isoformat(),
            fri.isoformat(),
        }

        # 5a. Invalid 0.25h increment (4.10) -> 422
        bad_inc = await client.put(
            f"/api/v1/timesheets/{timesheet_id}/draft",
            headers=emp_headers,
            json={
                "entries": [
                    {
                        "project_id": atlas_id,
                        "work_date": mon.isoformat(),
                        "hours": "4.10",
                    }
                ]
            },
        )
        assert bad_inc.status_code == 422

        # 5b. Unassigned project -> 403 TIMESHEET_PROJECT_NOT_ASSIGNED
        unassigned_try = await client.put(
            f"/api/v1/timesheets/{timesheet_id}/draft",
            headers=emp_headers,
            json={
                "entries": [
                    {
                        "project_id": unassigned_proj_id,
                        "work_date": mon.isoformat(),
                        "hours": "4.00",
                    }
                ]
            },
        )
        assert unassigned_try.status_code == 403
        assert (
            unassigned_try.json()["detail"]["code"]
            == "TIMESHEET_PROJECT_NOT_ASSIGNED"
        )

        # 5c. Logging hours on APPROVED leave date (Thu) -> 422 TIMESHEET_CONFLICTS_WITH_APPROVED_LEAVE
        leave_conflict_try = await client.put(
            f"/api/v1/timesheets/{timesheet_id}/draft",
            headers=emp_headers,
            json={
                "entries": [
                    {
                        "project_id": atlas_id,
                        "work_date": thu.isoformat(),
                        "hours": "2.00",
                    }
                ]
            },
        )
        assert leave_conflict_try.status_code == 422
        assert (
            leave_conflict_try.json()["detail"]["code"]
            == "TIMESHEET_CONFLICTS_WITH_APPROVED_LEAVE"
        )

        # 5d. Exceeding daily hard cap across projects (10.00 + 6.25 = 16.25 > 16.00) -> 422 TIMESHEET_DAILY_HARD_CAP_EXCEEDED
        hard_cap_try = await client.put(
            f"/api/v1/timesheets/{timesheet_id}/draft",
            headers=emp_headers,
            json={
                "entries": [
                    {
                        "project_id": atlas_id,
                        "work_date": mon.isoformat(),
                        "hours": "10.00",
                    },
                    {
                        "project_id": bench_id,
                        "work_date": mon.isoformat(),
                        "hours": "6.25",
                    },
                ]
            },
        )
        assert hard_cap_try.status_code == 422
        assert (
            hard_cap_try.json()["detail"]["code"]
            == "TIMESHEET_DAILY_HARD_CAP_EXCEEDED"
        )

        # 5e. Valid draft save (Mon: 7.75 Atlas + 0.25 Bench = 8.00; Tue: 8.50 Atlas) = 16.50h Week 1
        draft_ok = await client.put(
            f"/api/v1/timesheets/{timesheet_id}/draft",
            headers=emp_headers,
            json={
                "notes": "Completed Atlas sprint deliverables",
                "entries": [
                    {
                        "project_id": atlas_id,
                        "work_date": mon.isoformat(),
                        "hours": "7.75",
                        "task_note": "API design",
                    },
                    {
                        "project_id": bench_id,
                        "work_date": mon.isoformat(),
                        "hours": "0.25",
                        "task_note": "Standup",
                    },
                    {
                        "project_id": atlas_id,
                        "work_date": tue.isoformat(),
                        "hours": "8.50",
                        "task_note": "Implementation",
                    },
                ],
            },
        )
        assert draft_ok.status_code == 200, draft_ok.text
        saved_grid = draft_ok.json()["data"]
        assert Decimal(saved_grid["total_hours"]) == Decimal("16.50")
        assert Decimal(saved_grid["daily_totals"][mon.isoformat()]) == Decimal("8.00")

        # Also log 23.50h in Week 2 of the fortnight -> Fortnight total = 40.00 / 80.00 = 50.0%!
        ts_w2 = await client.get(
            f"/api/v1/timesheets?week_start={week2_monday.isoformat()}",
            headers=emp_headers,
        )
        ts_w2_id = ts_w2.json()["data"]["id"]
        w2_draft = await client.put(
            f"/api/v1/timesheets/{ts_w2_id}/draft",
            headers=emp_headers,
            json={
                "entries": [
                    {
                        "project_id": atlas_id,
                        "work_date": week2_monday.isoformat(),
                        "hours": "8.00",
                    },
                    {
                        "project_id": atlas_id,
                        "work_date": (week2_monday + timedelta(days=1)).isoformat(),
                        "hours": "8.00",
                    },
                    {
                        "project_id": atlas_id,
                        "work_date": (week2_monday + timedelta(days=2)).isoformat(),
                        "hours": "7.50",
                    },
                ]
            },
        )
        assert w2_draft.status_code == 200
        fp = w2_draft.json()["data"]["fortnight_progress"]
        assert Decimal(fp["combined_hours"]) == Decimal("40.00")
        assert Decimal(fp["target_hours"]) == Decimal("80.00")
        assert Decimal(fp["progress_pct"]) == Decimal("50.0")

        # 5f. Submit Week 1 timesheet -> PENDING, and verify PUT /draft is now LOCKED (403 TIMESHEET_LOCKED)!
        submit_resp = await client.post(
            f"/api/v1/timesheets/{timesheet_id}/submit",
            headers=emp_headers,
        )
        assert submit_resp.status_code == 200
        assert submit_resp.json()["data"]["status"] == "PENDING"

        locked_draft_resp = await client.put(
            f"/api/v1/timesheets/{timesheet_id}/draft",
            headers=emp_headers,
            json={"entries": []},
        )
        assert locked_draft_resp.status_code == 403
        assert locked_draft_resp.json()["detail"]["code"] == "TIMESHEET_LOCKED"
        assert locked_draft_resp.json()["detail"]["detail"] == "Timesheet Locked"

        # 6. Dashboard Summary check for Manager (1 pending approval) & Employee (40.00 / 80.00h = 50.0%, 10.0d leave)
        mgr_dash = await client.get(
            f"/api/v1/dashboard/summary?week_start={mon.isoformat()}",
            headers=mgr_headers,
        )
        assert mgr_dash.status_code == 200
        assert mgr_dash.json()["data"]["pending_approvals"] == 1

        emp_dash = await client.get(
            f"/api/v1/dashboard/summary?week_start={mon.isoformat()}",
            headers=emp_headers,
        )
        assert emp_dash.status_code == 200
        dash_data = emp_dash.json()["data"]
        assert Decimal(dash_data["hours_logged"]) == Decimal("40.00")
        assert Decimal(dash_data["target_hours"]) == Decimal("80.00")
        assert Decimal(dash_data["utilization_pct"]) == Decimal("50.0")
        assert Decimal(dash_data["leave_balance"]) == Decimal("10.0")
        assert len(dash_data["daily_bar_chart"]) == 7
        # Wed (holiday) & Thu (approved leave) have 0.00 target_hours on bar chart
        assert Decimal(dash_data["daily_bar_chart"][0]["logged_hours"]) == Decimal("8.00")
        assert Decimal(dash_data["daily_bar_chart"][2]["target_hours"]) == Decimal("0.00")
        assert Decimal(dash_data["daily_bar_chart"][3]["target_hours"]) == Decimal("0.00")
        assert len(dash_data["upcoming_holidays"]) >= 1
        assert len(dash_data["recent_timesheets"]) == 2

        # 7. Approvals & Mandatory Adjustment Workflow
        pending_queue = await client.get(
            "/api/v1/approvals/pending", headers=mgr_headers
        )
        assert pending_queue.status_code == 200
        assert len(pending_queue.json()["data"]) == 1
        assert pending_queue.json()["data"][0]["id"] == timesheet_id

        # 7a. Adjustment comment < 10 chars rejected with 422
        short_adj = await client.post(
            f"/api/v1/approvals/{timesheet_id}/request-adjustment",
            headers=mgr_headers,
            json={"comment": "Too short"},
        )
        assert short_adj.status_code == 422

        # 7b. Valid >=10-char adjustment comment unlocks timesheet in ADJUSTMENT_REQUESTED
        valid_adj = await client.post(
            f"/api/v1/approvals/{timesheet_id}/request-adjustment",
            headers=mgr_headers,
            json={"comment": "Please break down Tuesday Atlas hours with task note."},
        )
        assert valid_adj.status_code == 200
        assert valid_adj.json()["data"]["status"] == "ADJUSTMENT_REQUESTED"

        # Employee can now edit draft again and re-submit!
        resave_draft = await client.put(
            f"/api/v1/timesheets/{timesheet_id}/draft",
            headers=emp_headers,
            json={
                "notes": "Updated Tuesday breakdown as requested",
                "entries": [
                    {
                        "project_id": atlas_id,
                        "work_date": mon.isoformat(),
                        "hours": "8.00",
                        "task_note": "API design & standup",
                    },
                    {
                        "project_id": atlas_id,
                        "work_date": tue.isoformat(),
                        "hours": "8.00",
                        "task_note": "Endpoint implementation & unit tests",
                    },
                ],
            },
        )
        assert resave_draft.status_code == 200

        resubmit = await client.post(
            f"/api/v1/timesheets/{timesheet_id}/submit",
            headers=emp_headers,
        )
        assert resubmit.status_code == 200
        assert resubmit.json()["data"]["status"] == "PENDING"

        # 7c. Manager approves -> permanently locked as APPROVED!
        approve_ts = await client.post(
            f"/api/v1/approvals/{timesheet_id}/approve",
            headers=mgr_headers,
        )
        assert approve_ts.status_code == 200
        approved_data = approve_ts.json()["data"]
        assert approved_data["status"] == "APPROVED"
        assert approved_data["approved_by"] == manager_id
        assert approved_data["approved_at"] is not None

        post_approve_edit = await client.put(
            f"/api/v1/timesheets/{timesheet_id}/draft",
            headers=emp_headers,
            json={"entries": []},
        )
        assert post_approve_edit.status_code == 403
        assert post_approve_edit.json()["detail"]["code"] == "TIMESHEET_LOCKED"

    await engine.dispose()
    reset_db_state(None)
    get_settings.cache_clear()
