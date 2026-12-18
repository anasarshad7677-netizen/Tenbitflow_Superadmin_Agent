import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo
from bson import ObjectId
from db.mongo_client import get_db, get_pkt_day_range


def _serialize_id(val):
    if isinstance(val, ObjectId):
        return str(val)
    if isinstance(val, datetime):
        return val.isoformat()
    return val


def _seconds_to_hours(sec) -> float:
    try:
        return round(float(sec or 0) / 3600.0, 2)
    except (TypeError, ValueError):
        return 0.0


def _extract_bonus_from_earnings(earnings) -> float:
    """Safely extract any bonus-like amount from earnings dict or list."""
    total_bonus = 0.0
    if isinstance(earnings, dict):
        for k, v in earnings.items():
            if "bonus" in str(k).lower() and isinstance(v, (int, float)):
                total_bonus += float(v)
    elif isinstance(earnings, list):
        for item in earnings:
            if isinstance(item, dict):
                label = str(item.get("name") or item.get("title") or item.get("type") or "").lower()
                amt = item.get("amount") or item.get("value") or 0
                if "bonus" in label and isinstance(amt, (int, float)):
                    total_bonus += float(amt)
    return round(total_bonus, 2)


def _fuzzy_score(query: str, text: str) -> float:
    """Return a 0.0–1.0 similarity score handling typos, missing spaces, and partials."""
    q = re.sub(r"[^a-z0-9]+", " ", (query or "").lower()).strip()
    t = re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()
    if not q or not t:
        return 0.0
    if q in t:
        return 1.0
    q_compact = q.replace(" ", "")
    t_compact = t.replace(" ", "")
    if q_compact in t_compact:
        return 0.95

    best = SequenceMatcher(None, q_compact, t_compact).ratio()
    q_words = q.split()
    t_words = t.split()
    if q_words and t_words:
        word_scores = [
            max(SequenceMatcher(None, qw, tw).ratio() for tw in t_words)
            for qw in q_words
        ]
        avg_word_score = sum(word_scores) / len(word_scores)
        best = max(best, avg_word_score)
    return round(best, 3)


def _find_best_suggestions(
    query: str,
    candidates: list[str],
    threshold: float = 0.55,
    limit: int = 3,
) -> list[str]:
    """Return top matching strings for 'Did you mean...?' suggestions."""
    scored = []
    seen = set()
    for c in candidates:
        if not c or c in seen:
            continue
        seen.add(c)
        score = _fuzzy_score(query, c)
        if score >= threshold:
            scored.append((score, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in scored[:limit]]


def _find_employee_with_fallback(db, query_str: str):
    """Find an employee by exact/regex match, or fall back to fuzzy matching."""
    q = (query_str or "").strip()
    if not q:
        return None, []

    emp = db["employees"].find_one(
        {
            "$or": [
                {"employeeId": {"$regex": f"^{re.escape(q)}$", "$options": "i"}},
                {"employeeName": {"$regex": re.escape(q), "$options": "i"}},
            ]
        },
        {"password": 0, "__v": 0},
    )
    if emp:
        return emp, []

    all_emps = list(
        db["employees"].find(
            {},
            {
                "employeeId": 1,
                "employeeName": 1,
                "designation": 1,
                "role": 1,
                "employeeStatus": 1,
                "departments": 1,
                "isOrganogramRoot": 1,
                "employmentHistory": 1,
                "qualifications": 1,
                "leaveQuota": 1,
                "cplEligible": 1,
                "cplMinutesBucket": 1,
                "payrollCategory": 1,
                "salaryHistory": 1,
                "allowances": 1,
                "salaryDivisor": 1,
                "otThresholdHours": 1,
                "otHourlyRate": 1,
                "otMultiplier": 1,
                "sundayRule": 1,
                "ratePerKm": 1,
            },
        )
    )
    best_emp = None
    best_score = 0.0
    labels = []
    for e in all_emps:
        ename = e.get("employeeName") or ""
        eid = e.get("employeeId") or ""
        if ename:
            labels.append(f"{ename} ({eid})" if eid else ename)
        score = max(_fuzzy_score(q, ename), _fuzzy_score(q, eid))
        if score > best_score:
            best_score = score
            best_emp = e

    if best_emp and best_score >= 0.72:
        return best_emp, []

    suggestions = _find_best_suggestions(q, labels, threshold=0.52, limit=3)
    return None, suggestions


def get_employee_attendance(
    employee_id: str | None = None,
    name: str | None = None,
    date_str: str | None = None,
) -> dict:
    db = get_db()
    emp_filter: dict = {}

    if employee_id:
        emp_filter["employeeId"] = str(employee_id).strip()
    if name:
        emp_filter["employeeName"] = {
            "$regex": re.escape(name.strip()),
            "$options": "i",
        }

    if not emp_filter:
        return {"error": "Please provide employee_id or name."}

    emp = db["employees"].find_one(
        emp_filter,
        {
            "password": 0,
            "basicPay": 0,
            "grossSalary": 0,
            "salaryHistory": 0,
        },
    )
    suggestions = []
    if not emp:
        query_ref = (name or employee_id or "").strip()
        emp, suggestions = _find_employee_with_fallback(db, query_ref)
        if not emp:
            return {
                "found": False,
                "message": f"No employee found matching id={employee_id!r}, name={name!r}.",
                "suggestions": suggestions,
            }

    start_utc, end_utc = get_pkt_day_range(date_str)
    att_records = list(
        db["attendances"].find(
            {
                "employee": emp["_id"],
                "date": {"$gte": start_utc, "$lt": end_utc},
            }
        )
    )

    if not att_records and not date_str:
        att_records = list(
            db["attendances"]
            .find({"employee": emp["_id"]})
            .sort("date", -1)
            .limit(3)
        )

    formatted_attendance = [
        {
            "date": _serialize_id(rec.get("date")),
            "status": rec.get("status"),
            "dayStatus": rec.get("dayStatus"),
            "checkIn": _serialize_id(rec.get("checkIn")),
            "checkOut": _serialize_id(rec.get("checkOut")),
            "hours": rec.get("hours", 0),
            "productiveDuration": rec.get("productiveDuration", 0),
            "reason": rec.get("reason"),
        }
        for rec in att_records
    ]

    return {
        "found": True,
        "employee": {
            "id": str(emp["_id"]),
            "employeeId": emp.get("employeeId"),
            "employeeName": emp.get("employeeName"),
            "designation": emp.get("designation"),
            "employeeStatus": emp.get("employeeStatus"),
        },
        "attendance_records": formatted_attendance,
    }


def get_project_details_and_working(project_query: str) -> dict:
    db = get_db()
    q = (project_query or "").strip()
    if not q:
        return {"found": False, "message": "project_query is required."}

    pattern = {"$regex": re.escape(q), "$options": "i"}
    project = db["projects"].find_one(
        {
            "$or": [
                {"projectName": pattern},
                {"name": pattern},
                {"companyName": pattern},
                {"projectCode": pattern},
                {"companyCode": pattern},
            ]
        }
    )

    if not project:
        all_projs = list(db["projects"].find({}, {"projectName": 1, "name": 1, "projectCode": 1}))
        best_proj = None
        best_score = 0.0
        labels = []
        for p in all_projs:
            pname = p.get("projectName") or p.get("name") or ""
            pcode = p.get("projectCode") or ""
            if pname:
                labels.append(f"{pname} ({pcode})" if pcode else pname)
            score = max(_fuzzy_score(q, pname), _fuzzy_score(q, pcode))
            if score > best_score:
                best_score = score
                best_proj = p

        if best_proj and best_score >= 0.72:
            project = best_proj
        else:
            suggestions = _find_best_suggestions(q, labels, threshold=0.52, limit=3)
            return {
                "found": False,
                "message": f"No project found matching {project_query!r}.",
                "suggestions": suggestions,
            }

    proj_id = project["_id"]
    tasks = list(db["tasks"].find({"project": proj_id}))

    emp_ids = set()
    for t in tasks:
        if t.get("employee"):
            emp_ids.add(t["employee"])
        for eid in t.get("employees", []):
            emp_ids.add(eid)

    emp_map = {}
    if emp_ids:
        for e in db["employees"].find(
            {"_id": {"$in": list(emp_ids)}},
            {"employeeName": 1, "employeeId": 1},
        ):
            emp_map[str(e["_id"])] = f"{e.get('employeeName', 'Unknown')} ({e.get('employeeId', 'N/A')})"

    task_summaries = []
    for t in tasks:
        assignees = [emp_map.get(str(eid), str(eid)) for eid in t.get("employees", [])]
        if not assignees and t.get("employee"):
            assignees = [emp_map.get(str(t["employee"]), str(t["employee"]))]

        task_summaries.append(
            {
                "title": t.get("title"),
                "status": t.get("status"),
                "progress": t.get("progress", 0),
                "assignees": assignees,
                "pendingReason": t.get("pendingReason"),
                "updatedAt": _serialize_id(t.get("updatedAt")),
            }
        )

    blockers = [
        {
            "reason": phase.get("blockerReason") or phase.get("reason"),
            "entityName": phase.get("entityName"),
            "notes": phase.get("notes"),
            "startDate": _serialize_id(phase.get("blockerStartDate") or phase.get("startDate")),
        }
        for phase in project.get("sprintPhases", [])
        if phase.get("isBlocked") or phase.get("entityType") == "Blocker"
    ]

    recent_comments = [
        {
            "text": c.get("text"),
            "createdAt": _serialize_id(c.get("createdAt")),
        }
        for c in (project.get("comments") or [])[-5:]
    ]

    return {
        "found": True,
        "project": {
            "id": str(proj_id),
            "name": project.get("projectName") or project.get("name"),
            "code": project.get("projectCode"),
            "status": project.get("status"),
            "description": project.get("description"),
            "startDate": _serialize_id(project.get("startDate")),
            "endDate": _serialize_id(project.get("endDate")),
        },
        "tasks_count": len(task_summaries),
        "tasks": task_summaries,
        "blockers": blockers,
        "recent_updates": recent_comments,
    }


def get_expired_deadline_projects(reference_date_str: str | None = None) -> dict:
    db = get_db()
    tz = ZoneInfo("Asia/Karachi")
    if reference_date_str:
        ref_dt = datetime.strptime(reference_date_str, "%Y-%m-%d").replace(
            hour=23, minute=59, second=59, tzinfo=tz
        ).astimezone(ZoneInfo("UTC"))
    else:
        ref_dt = datetime.now(tz).astimezone(ZoneInfo("UTC"))

    expired_cursor = db["projects"].find(
        {
            "endDate": {"$lt": ref_dt},
            "status": {"$nin": ["completed", "Completed", "closed", "Closed"]},
        }
    )

    expired_projects = []
    for proj in expired_cursor:
        open_tasks_count = db["tasks"].count_documents(
            {
                "project": proj["_id"],
                "status": {"$nin": ["Completed"]},
            }
        )
        expired_projects.append(
            {
                "id": str(proj["_id"]),
                "name": proj.get("projectName") or proj.get("name"),
                "code": proj.get("projectCode"),
                "status": proj.get("status"),
                "endDate": _serialize_id(proj.get("endDate")),
                "open_tasks_count": open_tasks_count,
            }
        )

    return {
        "reference_time_utc": ref_dt.isoformat(),
        "expired_count": len(expired_projects),
        "projects": expired_projects,
    }


def get_attendance_summary_by_date(date_str: str = None) -> dict:
    """Get company-wide attendance summary (Present, Absent, Leave, etc.) for a given date."""
    db = get_db()
    if not date_str:
        latest = db["attendances"].find_one(sort=[("date", -1)])
        if not latest or not latest.get("date"):
            return {"message": "No attendance records found in database."}
        target_date = str(latest["date"])[:10]
    else:
        target_date = date_str[:10]

    records = list(
        db["attendances"].find(
            {"date": {"$regex": f"^{re.escape(target_date)}"}},
            {"employee": 1, "status": 1, "dayStatus": 1, "hours": 1, "productiveDuration": 1},
        )
    )
    if not records:
        return {"date": target_date, "total_records": 0, "message": f"No attendance found for {target_date}."}

    emp_ids = [r["employee"] for r in records if r.get("employee")]
    emp_map = {
        e["_id"]: f"{e.get('employeeName', 'Unknown')} ({e.get('employeeId', 'N/A')})"
        for e in db["employees"].find({"_id": {"$in": emp_ids}}, {"employeeName": 1, "employeeId": 1})
    }

    summary = {}
    for r in records:
        st = r.get("status") or r.get("dayStatus") or "Unknown"
        emp_label = emp_map.get(r.get("employee"), str(r.get("employee")))
        summary.setdefault(st, []).append(emp_label)

    return {
        "date": target_date,
        "total_records": len(records),
        "counts_by_status": {k: len(v) for k, v in summary.items()},
        "employees_by_status": summary,
    }


def get_all_projects_overview() -> dict:
    """Get overview of real active/tracked projects (excluding empty company/office placeholders)."""
    db = get_db()
    projects = list(
        db["projects"].find(
            {},
            {
                "projectName": 1,
                "name": 1,
                "projectCode": 1,
                "companyCode": 1,
                "status": 1,
                "members": 1,
                "startDate": 1,
            },
        )
    )
    items = []
    status_counts = {}
    for p in projects:
        code = str(p.get("projectCode") or p.get("companyCode") or "N/A")
        members = p.get("members") or []
        name = p.get("projectName") or p.get("name") or "Unnamed"

        if len(members) == 0 and (code.startswith("CMP-") or code == "HO001" or name.lower() == "head office"):
            continue

        st = p.get("status") or "Unknown"
        status_counts[st] = status_counts.get(st, 0) + 1
        items.append(
            {
                "name": name,
                "code": code,
                "status": st,
                "team_size": len(members),
            }
        )
    return {
        "total_projects": len(items),
        "status_breakdown": status_counts,
        "projects": items,
    }


def get_employee_tasks(employee_query: str) -> dict:
    """Get assigned tasks, progress, and due dates for an employee by name or employeeId."""
    db = get_db()
    q = (employee_query or "").strip()
    query_filter = {
        "$or": [
            {"employeeId": {"$regex": re.escape(q), "$options": "i"}},
            {"employeeName": {"$regex": re.escape(q), "$options": "i"}},
        ]
    }
    tasks = list(
        db["tasks"]
        .find(
            query_filter,
            {"title": 1, "projectName": 1, "employeeName": 1, "employeeId": 1, "status": 1, "progress": 1, "dueDate": 1},
        )
        .sort("dueDate", 1)
        .limit(20)
    )
    if not tasks:
        _, suggestions = _find_employee_with_fallback(db, q)
        return {
            "query": employee_query,
            "total_tasks": 0,
            "message": f"No tasks found for '{employee_query}'.",
            "suggestions": suggestions,
        }

    formatted = []
    for t in tasks:
        formatted.append(
            {
                "title": t.get("title"),
                "project": t.get("projectName"),
                "employee": f"{t.get('employeeName')} ({t.get('employeeId')})",
                "status": t.get("status"),
                "progress": t.get("progress"),
                "dueDate": str(t.get("dueDate"))[:10] if t.get("dueDate") else None,
            }
        )
    return {"query": employee_query, "total_tasks": len(formatted), "tasks": formatted}


def get_attendance_ranking(status: str = "Absent", limit: int = 5) -> dict:
    """Rank employees by count of a specific attendance status (e.g., 'Absent', 'Present', 'Leave')."""
    db = get_db()
    safe_status = re.escape((status or "Absent").strip())
    pipeline = [
        {"$match": {"status": {"$regex": f"^{safe_status}$", "$options": "i"}}},
        {"$group": {"_id": "$employee", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": int(limit or 5)},
    ]
    rows = list(db["attendances"].aggregate(pipeline))
    if not rows:
        return {"status": status, "message": f"No records found with status '{status}'."}

    emp_ids = [r["_id"] for r in rows if r.get("_id")]
    emp_map = {
        e["_id"]: {
            "name": e.get("employeeName", "Unknown"),
            "employeeId": e.get("employeeId", "N/A"),
        }
        for e in db["employees"].find({"_id": {"$in": emp_ids}}, {"employeeName": 1, "employeeId": 1})
    }

    ranking = []
    for r in rows:
        info = emp_map.get(r["_id"], {"name": "Unknown", "employeeId": str(r["_id"])})
        ranking.append(
            {
                "employeeId": info["employeeId"],
                "name": info["name"],
                "count": r["count"],
                "status": status,
            }
        )
    return {"status": status, "top_employees": ranking}


def get_client_details(client_query: str = None) -> dict:
    """Get client details by name/company or list all clients."""
    db = get_db()
    query_filter = {}
    q = (client_query or "").strip()
    if q:
        pat = {"$regex": re.escape(q), "$options": "i"}
        query_filter = {
            "$or": [
                {"name": pat},
                {"companyName": pat},
                {"email": pat},
            ]
        }
    clients = list(db["clients"].find(query_filter).limit(25))
    if not clients and q:
        all_clients = list(db["clients"].find({}).limit(100))
        labels = [
            f"{c.get('companyName')} ({c.get('name')})" if c.get("companyName") else (c.get("name") or "")
            for c in all_clients
        ]
        suggestions = _find_best_suggestions(q, labels, threshold=0.52, limit=3)
        return {
            "found": 0,
            "message": f"No matching client records found for '{client_query}'.",
            "suggestions": suggestions,
        }
    if not clients:
        return {"found": 0, "message": "No matching client records found."}

    rows = []
    for c in clients:
        rows.append(
            {
                "name": c.get("name") or "N/A",
                "companyName": c.get("companyName") or "N/A",
                "email": c.get("email") or "N/A",
                "contactNumber": c.get("contactNumber") or "N/A",
                "address": c.get("address") or "N/A",
                "status": c.get("status") or "N/A",
            }
        )
    return {"total": len(rows), "clients": rows}


def get_detailed_tasks(
    status_filter: str = None,
    employee_query: str = None,
    task_query: str = None,
    limit: int = 15,
) -> dict:
    """List or search tasks by status, employee, or task title/keyword from MongoDB tasks collection."""
    db = get_db()
    safe_limit = max(1, min(int(limit or 15), 30))

    conditions = []

    if status_filter and str(status_filter).strip():
        st = str(status_filter).strip().lower()
        st_clean = st.replace("_", " ").replace("-", " ").strip()
        if st_clean == "overdue":
            conditions.append(
                {
                    "$or": [
                        {"status": {"$regex": "overdue|late", "$options": "i"}},
                        {
                            "dueDate": {"$lt": datetime.now(timezone.utc)},
                            "status": {"$not": {"$regex": "completed|done", "$options": "i"}},
                        },
                    ]
                }
            )
        else:
            conditions.append({"status": {"$regex": re.escape(st_clean), "$options": "i"}})

    if employee_query and str(employee_query).strip():
        emp_q = re.escape(str(employee_query).strip())
        conditions.append(
            {
                "$or": [
                    {"employeeName": {"$regex": emp_q, "$options": "i"}},
                    {"employeeId": {"$regex": emp_q, "$options": "i"}},
                    {"assignedByName": {"$regex": emp_q, "$options": "i"}},
                ]
            }
        )

    tq_raw = str(task_query).strip() if task_query and str(task_query).strip() else ""
    if tq_raw:
        escaped = re.escape(tq_raw)
        flexible_pattern = re.sub(r"([a-zA-Z])$", r"\1s?", escaped)
        conditions.append(
            {
                "$or": [
                    {"title": {"$regex": flexible_pattern, "$options": "i"}},
                    {"description": {"$regex": flexible_pattern, "$options": "i"}},
                    {"projectName": {"$regex": flexible_pattern, "$options": "i"}},
                    {"clientName": {"$regex": flexible_pattern, "$options": "i"}},
                ]
            }
        )

    query_filter = {"$and": conditions} if conditions else {}
    total_matched = db["tasks"].count_documents(query_filter)

    projection = {
        "title": 1,
        "description": 1,
        "projectName": 1,
        "clientName": 1,
        "employeeName": 1,
        "employeeId": 1,
        "departmentName": 1,
        "assignedByName": 1,
        "status": 1,
        "time": 1,
        "weightage": 1,
        "progress": 1,
        "dueDate": 1,
        "checklist": 1,
    }

    cursor = db["tasks"].find(query_filter, projection).limit(safe_limit)
    tasks_out = []
    for t in cursor:
        due = t.get("dueDate")
        due_str = due.strftime("%Y-%m-%d %H:%M") if hasattr(due, "strftime") else (str(due) if due else "N/A")
        chk = t.get("checklist") or []
        tasks_out.append(
            {
                "title": t.get("title") or "Untitled Task",
                "description": (t.get("description") or "")[:120],
                "projectName": t.get("projectName") or "Independent",
                "clientName": t.get("clientName") or "N/A",
                "assignee": t.get("employeeName") or "Unassigned",
                "employeeId": t.get("employeeId") or "N/A",
                "department": t.get("departmentName") or "N/A",
                "assignedBy": t.get("assignedByName") or "N/A",
                "status": t.get("status") or "N/A",
                "time": t.get("time") or "N/A",
                "weightage": t.get("weightage"),
                "progress": t.get("progress"),
                "dueDate": due_str,
                "checklistCount": len(chk) if isinstance(chk, list) else 0,
            }
        )

    if not tasks_out and tq_raw:
        candidate_docs = list(
            db["tasks"].find({}, {"title": 1, "projectName": 1, "clientName": 1}).limit(250)
        )
        candidate_labels = []
        for doc in candidate_docs:
            for field in ("title", "projectName", "clientName"):
                val = doc.get(field)
                if val and val != "N/A":
                    candidate_labels.append(str(val))
        suggestions = _find_best_suggestions(tq_raw, candidate_labels, threshold=0.50, limit=3)
        return {
            "totalMatched": 0,
            "returnedCount": 0,
            "tasks": [],
            "message": f"No exact task match for '{tq_raw}'.",
            "suggestions": suggestions,
        }

    return {
        "totalMatched": total_matched,
        "returnedCount": len(tasks_out),
        "tasks": tasks_out,
    }


def get_upcoming_meetings(from_date: str = None, limit: int = 20) -> dict:
    """Get upcoming or scheduled meeting sessions from meetingsessions."""
    db = get_db()
    target_from = (from_date or datetime.now().strftime("%Y-%m-%d"))[:10]
    sessions = list(
        db["meetingsessions"]
        .find(
            {"date": {"$gte": target_from}},
            {
                "meetingName": 1,
                "employeeName": 1,
                "date": 1,
                "startTime": 1,
                "endTime": 1,
                "duration": 1,
                "status": 1,
                "notes": 1,
            },
        )
        .sort([("date", 1), ("startTime", 1)])
        .limit(int(limit or 20))
    )

    if not sessions:
        return {
            "from_date": target_from,
            "count": 0,
            "message": f"No upcoming meeting sessions found from {target_from}.",
        }

    items = []
    for s in sessions:
        items.append(
            {
                "meetingName": s.get("meetingName") or "Meeting",
                "employeeName": s.get("employeeName") or "N/A",
                "date": str(s.get("date"))[:10] if s.get("date") else None,
                "startTime": s.get("startTime") or "N/A",
                "endTime": s.get("endTime") or "N/A",
                "duration": s.get("duration") or "N/A",
                "status": s.get("status") or "N/A",
                "notes": s.get("notes") or "",
            }
        )
    return {"from_date": target_from, "count": len(items), "meetings": items}


def get_employee_idle_time(employee_query: str = None, date_str: str = None, limit: int = 15) -> dict:
    """Get idle duration from attendance records for an employee or across recent records."""
    db = get_db()
    query: dict = {}
    if date_str:
        query["date"] = {"$regex": f"^{re.escape(date_str[:10])}"}

    emp_map = {}
    if employee_query:
        q = str(employee_query).strip()
        pat = {"$regex": re.escape(q), "$options": "i"}
        matched_emps = list(
            db["employees"].find(
                {"$or": [{"employeeName": pat}, {"employeeId": pat}]},
                {"_id": 1, "employeeName": 1, "employeeId": 1},
            )
        )
        if not matched_emps:
            emp_fb, suggestions = _find_employee_with_fallback(db, q)
            if emp_fb:
                matched_emps = [emp_fb]
            else:
                return {
                    "query": employee_query,
                    "message": f"No employee found matching '{employee_query}'.",
                    "suggestions": suggestions,
                }
        emp_obj_ids = [e["_id"] for e in matched_emps]
        query["employee"] = {"$in": emp_obj_ids}
        emp_map = {e["_id"]: f"{e.get('employeeName')} ({e.get('employeeId')})" for e in matched_emps}

    records = list(
        db["attendances"]
        .find(
            query,
            {"employee": 1, "date": 1, "idleDuration": 1, "approvedIdleDuration": 1, "status": 1},
        )
        .sort("date", -1)
        .limit(int(limit or 15))
    )

    if not records:
        return {"count": 0, "message": "No attendance idle records found."}

    if not emp_map:
        ids = [r["employee"] for r in records if r.get("employee")]
        emp_map = {
            e["_id"]: f"{e.get('employeeName', 'Unknown')} ({e.get('employeeId', 'N/A')})"
            for e in db["employees"].find({"_id": {"$in": ids}}, {"employeeName": 1, "employeeId": 1})
        }

    items = []
    for r in records:
        items.append(
            {
                "employee": emp_map.get(r.get("employee"), str(r.get("employee"))),
                "date": str(r.get("date"))[:10] if r.get("date") else None,
                "status": r.get("status") or "N/A",
                "idleDuration": r.get("idleDuration") if r.get("idleDuration") is not None else 0,
                "approvedIdleDuration": r.get("approvedIdleDuration") if r.get("approvedIdleDuration") is not None else 0,
            }
        )

    return {"count": len(items), "idle_records": items}


def get_employee_payslip_and_leaves(employee_query: str, month: int = None, year: int = None) -> dict:
    """Get individual payslip (gross, deductions, bonus, net pay) and leave history for an employee."""
    db = get_db()
    q = (employee_query or "").strip()
    emp = db["employees"].find_one(
        {
            "$or": [
                {"employeeName": {"$regex": re.escape(q), "$options": "i"}},
                {"employeeId": {"$regex": re.escape(q), "$options": "i"}},
            ]
        },
        {"_id": 1, "employeeId": 1, "employeeName": 1, "designation": 1},
    )
    if not emp:
        emp, suggestions = _find_employee_with_fallback(db, q)
        if not emp:
            return {
                "found": False,
                "message": f"No employee found matching '{employee_query}'.",
                "suggestions": suggestions,
            }

    sal_query: dict = {
        "$or": [
            {"employeeId": emp.get("employeeId")},
            {"employeeId": str(emp.get("_id"))},
            {"employeeId": emp.get("_id")},
        ]
    }
    if month is not None:
        sal_query["month"] = int(month)
    if year is not None:
        sal_query["year"] = int(year)

    salaries = list(db["salaries"].find(sal_query).sort([("year", -1), ("month", -1)]).limit(6))
    payslips = []
    for s in salaries:
        summary = s.get("summary") or {}
        deductions = s.get("deductions") or {}
        earnings = s.get("earnings") or {}
        overtime = s.get("overtime") or {}
        payslips.append(
            {
                "month": s.get("month"),
                "year": s.get("year"),
                "status": s.get("status") or "N/A",
                "grossSalary": summary.get("grossSalary", 0),
                "totalDeductions": summary.get("totalDeductions", 0),
                "netPay": summary.get("netPay", 0),
                "bonus": _extract_bonus_from_earnings(earnings),
                "absentDays": s.get("absentDays", 0),
                "absentDeduction": s.get("absentDeduction", 0),
                "overtimeAmount": overtime.get("amount", 0) if isinstance(overtime, dict) else 0,
                "deductionsBreakdown": deductions,
            }
        )

    leaves = list(
        db["leaves"]
        .find(
            {"employee": {"$in": [emp.get("_id"), str(emp.get("_id")), emp.get("employeeId")]}},
            {"leaveType": 1, "fromDate": 1, "toDate": 1, "status": 1, "leaveDeduction": 1, "reason": 1},
        )
        .sort("fromDate", -1)
        .limit(10)
    )
    leave_rows = [
        {
            "leaveType": lv.get("leaveType") or "N/A",
            "fromDate": str(lv.get("fromDate"))[:10] if lv.get("fromDate") else None,
            "toDate": str(lv.get("toDate"))[:10] if lv.get("toDate") else None,
            "status": lv.get("status") or "N/A",
            "leaveDeduction": lv.get("leaveDeduction", 0),
            "reason": lv.get("reason") or "",
        }
        for lv in leaves
    ]

    return {
        "employee": {
            "employeeId": emp.get("employeeId"),
            "employeeName": emp.get("employeeName"),
            "designation": emp.get("designation") or "N/A",
        },
        "payslips": payslips,
        "leaves": leave_rows,
    }


def get_company_payroll_register(month: int = None, year: int = None, limit: int = 25) -> dict:
    """Get company payroll register with resolved employee names and IDs."""
    db = get_db()
    safe_limit = max(1, min(int(limit or 25), 50))

    emp_map = {}
    for emp in db["employees"].find({}, {"_id": 1, "employeeId": 1, "employeeName": 1}):
        info = {
            "employeeId": emp.get("employeeId") or "N/A",
            "employeeName": emp.get("employeeName") or "Unknown",
        }
        emp_map[str(emp.get("_id"))] = info
        if emp.get("employeeId"):
            emp_map[str(emp.get("employeeId"))] = info

    query: dict = {}
    if month is not None:
        query["month"] = int(month)
    if year is not None:
        query["year"] = int(year)

    salaries = list(
        db["salaries"].find(query).sort([("year", -1), ("month", -1)]).limit(safe_limit)
    )

    records = []
    total_gross = total_bonus = total_deductions = total_net = 0.0

    for s in salaries:
        raw_ref = str(s.get("employeeId") or s.get("employee") or "")
        emp_info = emp_map.get(raw_ref, {"employeeId": raw_ref or "N/A", "employeeName": "Unknown"})

        summary = s.get("summary") or {}
        earnings = s.get("earnings") or {}
        gross = float(summary.get("grossSalary", 0) or 0)
        bonus = float(_extract_bonus_from_earnings(earnings) or 0)
        deductions = float(summary.get("totalDeductions", 0) or 0)
        net = float(summary.get("netPay", 0) or 0)

        total_gross += gross
        total_bonus += bonus
        total_deductions += deductions
        total_net += net

        records.append(
            {
                "employeeId": emp_info["employeeId"],
                "employeeName": emp_info["employeeName"],
                "grossSalary": gross,
                "bonus": bonus,
                "totalDeductions": deductions,
                "netPay": net,
                "absentDays": s.get("absentDays", 0),
                "status": s.get("status") or "N/A",
            }
        )

    return {
        "month": month,
        "year": year,
        "totals": {
            "totalGrossSalary": round(total_gross, 2),
            "totalBonus": round(total_bonus, 2),
            "totalDeductions": round(total_deductions, 2),
            "totalNetPay": round(total_net, 2),
        },
        "count": len(records),
        "records": records,
    }


def get_project_labour_costing() -> dict:
    """Get project-wise payroll/labour costing summary and logged task hours."""
    db = get_db()
    projects = list(db["projects"].find({}, {"_id": 1, "projectName": 1, "name": 1, "projectCode": 1}))
    proj_map = {}
    for p in projects:
        label = f"{p.get('projectName') or p.get('name') or 'Unnamed'} ({p.get('projectCode') or 'N/A'})"
        proj_map[str(p["_id"])] = label
        proj_map[p["_id"]] = label

    cost_by_project = {}
    for s in db["salaries"].find({}, {"projectId": 1, "summary": 1, "overtime": 1}):
        pid = s.get("projectId")
        key = str(pid) if pid is not None else "unassigned"
        label = proj_map.get(pid) or proj_map.get(str(pid)) or f"Project ({key})"
        summary = s.get("summary") or {}
        ot = s.get("overtime") or {}

        entry = cost_by_project.setdefault(
            key,
            {
                "project": label,
                "payroll_records": 0,
                "total_gross_salary": 0.0,
                "total_net_pay": 0.0,
                "total_overtime_amount": 0.0,
                "logged_task_hours": 0.0,
            },
        )
        entry["payroll_records"] += 1
        entry["total_gross_salary"] = round(entry["total_gross_salary"] + float(summary.get("grossSalary") or 0), 2)
        entry["total_net_pay"] = round(entry["total_net_pay"] + float(summary.get("netPay") or 0), 2)
        if isinstance(ot, dict):
            entry["total_overtime_amount"] = round(entry["total_overtime_amount"] + float(ot.get("amount") or 0), 2)

    for t in db["tasks"].find({}, {"project": 1, "projectName": 1, "totalWorkedSeconds": 1}):
        hours = _seconds_to_hours(t.get("totalWorkedSeconds"))
        if hours <= 0:
            continue
        p_key = str(t.get("project")) if t.get("project") is not None else (t.get("projectName") or "unassigned")
        if p_key in cost_by_project:
            cost_by_project[p_key]["logged_task_hours"] = round(cost_by_project[p_key]["logged_task_hours"] + hours, 2)

    items = list(cost_by_project.values())
    return {
        "project_count": len(items),
        "labour_costing": items,
    }


def get_employees_overview(limit: int = 10) -> dict:
    """List employee profiles (employeeId, employeeName, designation, role, status)."""
    db = get_db()
    safe_limit = max(1, min(int(limit or 10), 50))
    docs = list(
        db["employees"]
        .find(
            {},
            {
                "employeeId": 1,
                "employeeName": 1,
                "designation": 1,
                "role": 1,
                "employeeStatus": 1,
            },
        )
        .limit(safe_limit)
    )
    if not docs:
        return {"count": 0, "message": "No employee records found."}

    rows = [
        {
            "employeeId": d.get("employeeId") or "N/A",
            "employeeName": d.get("employeeName") or "N/A",
            "designation": d.get("designation") or "N/A",
            "role": d.get("role") or "N/A",
            "status": d.get("employeeStatus") or "N/A",
        }
        for d in docs
    ]
    return {"count": len(rows), "employees": rows}


def get_business_rules(category: str = None, scope_query: str = None) -> dict:
    """Read live business rules and policy settings from MongoDB collections."""
    db = get_db()
    existing_cols = set(db.list_collection_names())
    cat = (category or "").strip().lower()

    def _clean_doc(doc: dict | None) -> dict | None:
        if not doc:
            return None
        cleaned = dict(doc)
        cleaned.pop("_id", None)
        cleaned.pop("__v", None)
        return cleaned

    def _read_one(col_name: str) -> dict | None:
        if col_name not in existing_cols:
            return None
        return _clean_doc(db[col_name].find_one({}))

    def _read_many(col_name: str, limit: int = 20) -> list[dict]:
        if col_name not in existing_cols:
            return []
        rows = []
        for d in db[col_name].find({}).limit(limit):
            item = _clean_doc(d)
            if item is not None:
                rows.append(item)
        return rows

    global_doc = _read_one("globalsettings") or {}
    settings_doc = _read_one("settings") or {}
    short_leave_doc = _read_one("shortleavepolicies")

    overtime_from_db = {
        "otMultiplierCatA": global_doc.get("otMultiplierCatA"),
        "otMultiplierCatB": global_doc.get("otMultiplierCatB"),
        "otMultiplierCatC": global_doc.get("otMultiplierCatC"),
        "otMultiplierCatD": global_doc.get("otMultiplierCatD"),
        "otThresholdCatC": global_doc.get("otThresholdCatC"),
        "minOtDailyHours": global_doc.get("minOtDailyHours"),
    }

    leaves_from_db = {
        "shortLeavePolicy": short_leave_doc,
        "cplExpiryMonths": global_doc.get("cplExpiryMonths"),
        "cplMaxBalanceDays": global_doc.get("cplMaxBalanceDays"),
        "leaveSettings": _read_many("leavesettings"),
        "leaveTypes": _read_many("leavetypes"),
    }

    deductions_and_payroll_from_db = {
        "weeklyOffs": settings_doc.get("weeklyOffs"),
        "idleThresholdSeconds": settings_doc.get("idleThreshold"),
        "breakAllowanceSeconds": settings_doc.get("breakAllowance"),
        "namazTime": settings_doc.get("namazTime"),
        "namazDurationSeconds": settings_doc.get("namazDuration"),
        "monthlySalaryDivisor": global_doc.get("monthlySalaryDivisor"),
        "houseRentPercentage": global_doc.get("houseRentPercentage"),
        "utilitiesPercentage": global_doc.get("utilitiesPercentage"),
        "federalTaxRate": global_doc.get("federalTaxRate"),
        "taxExemptionLimit": global_doc.get("taxExemptionLimit"),
        "bonusDeductionPolicies": _read_many("bonusdeductionpolicies"),
    }

    extra_business_rules = _read_many("businessrules")
    if scope_query and str(scope_query).strip() and extra_business_rules:
        sq = str(scope_query).strip().lower()
        extra_business_rules = [
            r for r in extra_business_rules if sq in str(r).lower()
        ]

    if cat in {"overtime", "ot"}:
        return {
            "source": "mongodb",
            "category": "overtime",
            "overtime": overtime_from_db,
            "businessRulesCollection": extra_business_rules,
        }

    if cat in {"leave", "leaves", "short_leave", "short leave"}:
        return {
            "source": "mongodb",
            "category": "leaves",
            "leaves": leaves_from_db,
            "businessRulesCollection": extra_business_rules,
        }

    if cat in {"deduction", "deductions", "late", "payroll", "tax", "bonus"}:
        return {
            "source": "mongodb",
            "category": "deductions_and_payroll",
            "deductions_and_payroll": deductions_and_payroll_from_db,
            "businessRulesCollection": extra_business_rules,
        }

    return {
        "source": "mongodb",
        "scopeFilter": scope_query,
        "overtime": overtime_from_db,
        "leaves": leaves_from_db,
        "deductions_and_payroll": deductions_and_payroll_from_db,
        "businessRulesCollection": extra_business_rules,
    }


def get_departments_and_organogram(department_query: str = None, limit: int = 25) -> dict:
    """Get departments, department managers, headcounts, and organogram root within compact token limits."""
    db = get_db()
    safe_limit = max(1, min(int(limit or 25), 50))
    existing_cols = set(db.list_collection_names())

    emp_docs = list(
        db["employees"].find(
            {},
            {
                "employeeId": 1,
                "employeeName": 1,
                "designation": 1,
                "employeeStatus": 1,
                "departments": 1,
                "isOrganogramRoot": 1,
            },
        )
    )

    emp_by_id = {}
    organogram_roots = []

    for e in emp_docs:
        eid_str = str(e.get("_id"))
        info = {
            "employeeId": e.get("employeeId") or "N/A",
            "name": e.get("employeeName") or "N/A",
            "designation": e.get("designation") or "N/A",
            "status": e.get("employeeStatus") or "N/A",
        }
        emp_by_id[eid_str] = info
        if e.get("isOrganogramRoot"):
            organogram_roots.append(info)

    q_clean = (department_query or "").strip()
    is_filtered = bool(q_clean and q_clean.lower() not in {"all", "none", "null", "*"})
    dept_query_filter = {"name": {"$regex": re.escape(q_clean), "$options": "i"}} if is_filtered else {}

    dept_docs = list(db["departments"].find(dept_query_filter).limit(safe_limit))

    dept_members_map = {}
    for e in emp_docs:
        eid_str = str(e.get("_id"))
        info = emp_by_id[eid_str]
        raw_depts = e.get("departments")
        dept_ids = []
        if isinstance(raw_depts, list):
            dept_ids = [str(x) for x in raw_depts if x is not None]
        elif raw_depts is not None:
            dept_ids = [str(raw_depts)]

        for did in dept_ids:
            dept_members_map.setdefault(did, {})[eid_str] = info

    for col_name in ("overtimerecords", "attendances", "salaries"):
        if col_name not in existing_cols:
            continue
        cursor = db[col_name].find(
            {"departmentId": {"$ne": None}},
            {"departmentId": 1, "employeeId": 1, "employee": 1},
        ).limit(1000)
        for rec in cursor:
            did = str(rec.get("departmentId"))
            emp_ref = rec.get("employeeId") or rec.get("employee")
            emp_oid = str(emp_ref) if emp_ref else None
            if did and emp_oid and emp_oid in emp_by_id:
                dept_members_map.setdefault(did, {}).setdefault(emp_oid, emp_by_id[emp_oid])

    departments_out = []
    for d in dept_docs:
        did_str = str(d.get("_id"))
        mgr_id = str(d.get("manager")) if d.get("manager") else None
        mgr_info = emp_by_id.get(mgr_id)
        members_list = list(dept_members_map.get(did_str, {}).values())

        entry = {
            "departmentName": d.get("name") or "Unnamed Department",
            "status": d.get("status") or "N/A",
            "manager": f"{mgr_info['name']} ({mgr_info['employeeId']})" if mgr_info else "Unassigned",
            "headcount": len(members_list),
        }
        if is_filtered:
            entry["members"] = members_list[:15]

        departments_out.append(entry)

    return {
        "totalDepartments": len(departments_out),
        "totalEmployees": len(emp_docs),
        "organogramRoots": organogram_roots,
        "departments": departments_out,
    }


def get_leave_and_overtime_requests(
    request_type: str = "all",
    status: str = "Pending",
    employee_query: str = None,
    limit: int = 10,
) -> dict:
    """Get pending, approved, or rejected leave and overtime requests with employee names and current leave approvers."""
    db = get_db()
    safe_limit = max(1, min(int(limit or 10), 20))
    req_type = (request_type or "all").strip().lower()
    status_clean = (status or "Pending").strip()

    emp_docs = list(db["employees"].find({}, {"employeeId": 1, "employeeName": 1}))
    emp_by_id = {}
    matching_emp_ids = set()
    emp_filter_str = (employee_query or "").strip().lower()

    for e in emp_docs:
        oid = e.get("_id")
        oid_str = str(oid)
        eid = e.get("employeeId") or "N/A"
        ename = e.get("employeeName") or "N/A"
        emp_by_id[oid_str] = {"employeeId": eid, "name": ename}
        if emp_filter_str and (
            emp_filter_str in ename.lower() or emp_filter_str in str(eid).lower()
        ):
            matching_emp_ids.add(oid)

    dept_by_id = {
        str(d["_id"]): d.get("name", "Unnamed")
        for d in db["departments"].find({}, {"name": 1}).limit(50)
    }

    def _resolve_leave_approver(doc: dict) -> str:
        steps = doc.get("approvalSteps") or []
        curr_step_num = doc.get("currentStep")
        target_step = next(
            (s for s in steps if s.get("step") == curr_step_num),
            steps[-1] if steps else None,
        )
        if not target_step:
            return "Not specified"

        labels = []
        for ch in target_step.get("approverChoices") or []:
            atype = ch.get("approverType") or "Approver"
            spec_id = ch.get("specificEmployeeId")
            if spec_id and str(spec_id) in emp_by_id:
                m = emp_by_id[str(spec_id)]
                labels.append(f"{m['name']} ({m['employeeId']}) [{atype}]")
            else:
                labels.append(atype)
        return ", ".join(labels) if labels else "Not specified"

    result = {"statusFilter": status_clean}

    if req_type in {"all", "both", "leave", "leaves"}:
        leave_query: dict = {}
        if status_clean and status_clean.lower() != "all":
            leave_query["status"] = {"$regex": f"^{re.escape(status_clean)}$", "$options": "i"}
        if emp_filter_str:
            leave_query["employee"] = {"$in": list(matching_emp_ids)}

        total_leaves = db["leaves"].count_documents(leave_query)
        leaves_out = []
        for lv in db["leaves"].find(leave_query).sort("createdAt", -1).limit(safe_limit):
            emp_info = emp_by_id.get(str(lv.get("employee")), {})
            from_dt = lv.get("fromDate")
            to_dt = lv.get("toDate")
            leaves_out.append(
                {
                    "employeeId": emp_info.get("employeeId", "N/A"),
                    "employeeName": emp_info.get("name", "Unknown"),
                    "leaveType": lv.get("leaveType") or "N/A",
                    "fromDate": from_dt.strftime("%Y-%m-%d") if hasattr(from_dt, "strftime") else str(from_dt),
                    "toDate": to_dt.strftime("%Y-%m-%d") if hasattr(to_dt, "strftime") else str(to_dt),
                    "reason": (lv.get("reason") or "")[:60],
                    "status": lv.get("status") or "N/A",
                    "currentApprover": _resolve_leave_approver(lv),
                }
            )
        result["totalLeaveRequests"] = total_leaves
        result["leaveRequests"] = leaves_out

    if req_type in {"all", "both", "overtime", "ot"}:
        ot_query: dict = {}
        if status_clean and status_clean.lower() != "all":
            ot_query["status"] = {"$regex": f"^{re.escape(status_clean)}$", "$options": "i"}
        if emp_filter_str:
            ot_query["employeeId"] = {"$in": list(matching_emp_ids)}

        total_ot = db["overtimerecords"].count_documents(ot_query)
        ot_out = []
        for ot in db["overtimerecords"].find(ot_query).sort("date", -1).limit(safe_limit):
            emp_info = emp_by_id.get(str(ot.get("employeeId")), {})
            dt = ot.get("date")
            ot_out.append(
                {
                    "employeeId": emp_info.get("employeeId", "N/A"),
                    "employeeName": emp_info.get("name", "Unknown"),
                    "department": dept_by_id.get(str(ot.get("departmentId")), "N/A"),
                    "date": dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else str(dt),
                    "otHours": ot.get("calculatedOtHours"),
                    "otAmount": ot.get("otAmount"),
                    "status": ot.get("status") or "N/A",
                }
            )
        result["totalOvertimeRequests"] = total_ot
        result["overtimeRequests"] = ot_out

    return result


def get_employee_profile_and_compensation(employee_query: str) -> dict:
    """Get an employee's full profile, employment history, qualifications, leave quota, and compensation/OT settings."""
    db = get_db()
    q = (employee_query or "").strip()
    if not q:
        return {"error": "employee_query is required (name or employeeId)"}

    emp = db["employees"].find_one(
        {
            "$or": [
                {"employeeId": {"$regex": f"^{re.escape(q)}$", "$options": "i"}},
                {"employeeName": {"$regex": re.escape(q), "$options": "i"}},
            ]
        },
        {
            "password": 0,
            "__v": 0,
        },
    )

    if not emp:
        emp, suggestions = _find_employee_with_fallback(db, q)
        if not emp:
            return {
                "found": False,
                "message": f"No employee matched '{q}'.",
                "suggestions": suggestions,
            }

    def _fmt_date(val):
        return val.strftime("%Y-%m-%d") if hasattr(val, "strftime") else val

    sal_hist = emp.get("salaryHistory") or []
    latest_salary = None
    if isinstance(sal_hist, list) and sal_hist:
        last_sal = sal_hist[-1]
        if isinstance(last_sal, dict):
            latest_salary = {
                "basicPay": last_sal.get("basicPay", 0),
                "houseRent": last_sal.get("houseRent", 0),
                "utilities": last_sal.get("utilities", 0),
                "incomeTax": last_sal.get("incomeTax", 0),
                "allowances": last_sal.get("allowances", []),
                "startDate": _fmt_date(last_sal.get("startDate")),
                "endDate": _fmt_date(last_sal.get("endDate")),
            }

    emp_hist_clean = []
    for h in emp.get("employmentHistory") or []:
        if isinstance(h, dict):
            emp_hist_clean.append(
                {
                    "status": h.get("status"),
                    "date": _fmt_date(h.get("date")),
                }
            )

    dept_names = []
    raw_depts = emp.get("departments") or []
    if isinstance(raw_depts, list) and raw_depts:
        for d in db["departments"].find({"_id": {"$in": raw_depts}}, {"name": 1}):
            dept_names.append(d.get("name"))

    return {
        "found": True,
        "profile": {
            "employeeId": emp.get("employeeId") or "N/A",
            "employeeName": emp.get("employeeName") or "N/A",
            "designation": emp.get("designation") or "N/A",
            "role": emp.get("role") or "N/A",
            "employeeStatus": emp.get("employeeStatus") or "N/A",
            "departments": dept_names,
            "isOrganogramRoot": bool(emp.get("isOrganogramRoot", False)),
            "employmentHistory": emp_hist_clean,
            "qualifications": emp.get("qualifications") or [],
            "leaveQuota": emp.get("leaveQuota") or [],
            "cplEligible": bool(emp.get("cplEligible", False)),
            "cplMinutesBucket": emp.get("cplMinutesBucket", 0),
        },
        "compensationAndRules": {
            "payrollCategory": emp.get("payrollCategory") or "N/A",
            "latestSalaryStructure": latest_salary,
            "allowances": emp.get("allowances") or [],
            "salaryDivisor": emp.get("salaryDivisor"),
            "otThresholdHours": emp.get("otThresholdHours"),
            "otHourlyRate": emp.get("otHourlyRate"),
            "otMultiplier": emp.get("otMultiplier"),
            "sundayRule": emp.get("sundayRule") or "N/A",
            "ratePerKm": emp.get("ratePerKm", 0),
        },
    }