import inspect
import json
import os
import requests
from dotenv import load_dotenv
from tools.hr_pm_tools import (
    get_all_projects_overview,
    get_attendance_ranking,
    get_attendance_summary_by_date,
    get_business_rules,
    get_client_details,
    get_company_payroll_register,
    get_departments_and_organogram,
    get_detailed_tasks,
    get_employee_attendance,
    get_employee_idle_time,
    get_employee_payslip_and_leaves,
    get_employee_profile_and_compensation,
    get_employee_tasks,
    get_employees_overview,
    get_expired_deadline_projects,
    get_leave_and_overtime_requests,
    get_project_details_and_working,
    get_project_labour_costing,
    get_upcoming_meetings,
)

load_dotenv("config/.env")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")

TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "get_employees_overview",
            "description": "Get a list of employees with their employeeId, name, designation, role, and status.",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Number of employees to return (default 10)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_employee_attendance",
            "description": "Get attendance records for an employee by employee_id or name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_id": {"type": "string", "description": "Employee ID like '1-1-0001'"},
                    "name": {"type": "string", "description": "Employee name like 'Mazhar Uddin Ansari'"},
                    "date_str": {"type": "string", "description": "Optional date in YYYY-MM-DD format"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_departments_and_organogram",
            "description": "Get all departments, department managers, employee headcounts, and organogram root immediately. Leave department_query empty when user asks for all departments.",
            "parameters": {
                "type": "object",
                "properties": {
                    "department_query": {
                        "type": "string",
                        "description": "Leave empty for all departments; only pass a name if user asks for one specific department.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_attendance_ranking",
            "description": "Find employees with the most absences, presences, or leaves across all attendance records.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string", "description": "Attendance status like 'Absent', 'Present', or 'Leave'"},
                    "limit": {"type": "integer", "description": "Number of top employees to return (default 5)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_attendance_summary_by_date",
            "description": "Get company-wide attendance summary (Present, Absent, Leave, etc.) for a date or latest date.",
            "parameters": {
                "type": "object",
                "properties": {
                    "date_str": {"type": "string", "description": "Optional date in YYYY-MM-DD format"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_employee_profile_and_compensation",
            "description": "Get an individual employee's full profile, joining/employment history, qualifications, leave quota, payroll category (Cat A/B/C/D), allowances, salary structure, and overtime rules.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_query": {"type": "string", "description": "Employee name or employeeId like 'Mazhar' or '1-1-0001'"},
                },
                "required": ["employee_query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_leave_and_overtime_requests",
            "description": "Get leave requests or overtime (OT) requests with employee name, date, OT hours, OT amount, and approver.",
            "parameters": {
                "type": "object",
                "properties": {
                    "request_type": {
                        "type": "string",
                        "description": "Must be 'overtime' for overtime/OT queries, 'leaves' for leave queries, or 'all' only if both are asked.",
                    },
                    "status": {
                        "type": "string",
                        "description": "'Pending', 'Approved', 'Rejected', or 'All' (default 'Pending')",
                    },
                    "employee_query": {"type": "string", "description": "Optional employee name or ID filter"},
                    "limit": {"type": "integer", "description": "Max records to return (default 10)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_client_details",
            "description": "Get client details by name, company name, or email, or list all clients.",
            "parameters": {
                "type": "object",
                "properties": {
                    "client_query": {"type": "string", "description": "Optional client name or company filter"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_detailed_tasks",
            "description": "PRIMARY TASK TOOL: List all tasks in the database or search/filter tasks by task title/name (like 'Aslam Mart & Superstore'), status ('pending', 'in progress', 'review', 'completed', 'overdue'), or employee. Call with empty arguments to list tasks.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status_filter": {"type": "string", "description": "Optional status: 'pending', 'in progress', 'review', 'completed', or 'overdue'"},
                    "employee_query": {"type": "string", "description": "Optional employee name or ID"},
                    "task_query": {"type": "string", "description": "Optional task title or keyword like 'Aslam Mart & Superstore'"},
                    "limit": {"type": "integer", "description": "Max tasks to return (default 15)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_upcoming_meetings",
            "description": "Get upcoming or scheduled meeting sessions from a given date or today.",
            "parameters": {
                "type": "object",
                "properties": {
                    "from_date": {"type": "string", "description": "Optional start date in YYYY-MM-DD format"},
                    "limit": {"type": "integer", "description": "Max meetings to return (default 15)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_employee_idle_time",
            "description": "Get idle duration and approved idle duration from attendance records for an employee or recent records.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_query": {"type": "string", "description": "Optional employee name or ID"},
                    "date_str": {"type": "string", "description": "Optional date in YYYY-MM-DD format"},
                    "limit": {"type": "integer", "description": "Max records to return (default 15)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_employee_payslip_and_leaves",
            "description": "Get individual payslip (gross salary, deductions, bonus, overtime, absent days, net pay) and leave history for an employee.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_query": {"type": "string", "description": "Employee name or ID"},
                    "month": {"type": "integer", "description": "Optional month (1-12)"},
                    "year": {"type": "integer", "description": "Optional 4-digit year"},
                },
                "required": ["employee_query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_company_payroll_register",
            "description": "Get company payroll register with total gross salary, bonuses, deductions, net pay, and per-employee summary.",
            "parameters": {
                "type": "object",
                "properties": {
                    "month": {"type": "integer", "description": "Optional month (1-12)"},
                    "year": {"type": "integer", "description": "Optional 4-digit year"},
                    "limit": {"type": "integer", "description": "Max records to return (default 25)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_project_labour_costing",
            "description": "Get project-wise payroll/labour costing totals (gross salary, net pay, overtime) and logged task hours.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_project_details_and_working",
            "description": "Get details of a named project (like 'Ashwheelz' or 'Nationwide'). Note: if the user asks about a task name or independent item (like 'Aslam Mart'), use get_detailed_tasks instead.",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_query": {"type": "string", "description": "Project name or keyword"},
                },
                "required": ["project_query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_all_projects_overview",
            "description": "Get overview and counts of all projects in the company by status.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_employee_tasks",
            "description": "ONLY use when a specific employee name or ID is explicitly mentioned to check their assigned tasks. Do NOT use for listing all tasks or searching by task name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_query": {"type": "string", "description": "Specific employee name or ID"},
                },
                "required": ["employee_query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_expired_deadline_projects",
            "description": "Get active/non-completed projects whose deadline (endDate) has already passed.",
            "parameters": {
                "type": "object",
                "properties": {
                    "reference_date_str": {"type": "string", "description": "Optional reference date in YYYY-MM-DD"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_business_rules",
            "description": "Read company business rules and policy settings from MongoDB (overtime multipliers/thresholds, short leave and CPL settings, deductions, tax, salary divisor, and any businessrules records).",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {"type": "string", "description": "Optional category: 'overtime', 'leaves', or 'deductions'"},
                    "scope_query": {"type": "string", "description": "Optional scope or keyword filter"},
                },
            },
        },
    },
]

AVAILABLE_FUNCTIONS = {
    "get_employees_overview": get_employees_overview,
    "get_employee_attendance": get_employee_attendance,
    "get_departments_and_organogram": get_departments_and_organogram,
    "get_attendance_ranking": get_attendance_ranking,
    "get_attendance_summary_by_date": get_attendance_summary_by_date,
    "get_leave_and_overtime_requests": get_leave_and_overtime_requests,
    "get_client_details": get_client_details,
    "get_detailed_tasks": get_detailed_tasks,
    "get_employee_profile_and_compensation": get_employee_profile_and_compensation,
    "get_upcoming_meetings": get_upcoming_meetings,
    "get_employee_idle_time": get_employee_idle_time,
    "get_employee_payslip_and_leaves": get_employee_payslip_and_leaves,
    "get_company_payroll_register": get_company_payroll_register,
    "get_project_labour_costing": get_project_labour_costing,
    "get_project_details_and_working": get_project_details_and_working,
    "get_all_projects_overview": get_all_projects_overview,
    "get_employee_tasks": get_employee_tasks,
    "get_expired_deadline_projects": get_expired_deadline_projects,
    "get_business_rules": get_business_rules,
}

SYSTEM_PROMPT = (
    "You are the Super Admin / CEO assistant for Tenbit. "
    "Always use the provided tools to fetch live company data from the database before answering. "
    "For specific items, stores, clients, or tasks like 'Aslam Mart & Superstore', call `get_detailed_tasks(task_query=...)` (and/or `get_client_details`). "
    "Never invent employee names, attendance statuses, project progress, tasks, deadlines, or policy numbers. "
    "If a tool returns matching records (such as `returnedCount > 0` or `found: True`), present those exact details clearly—never say no records exist when matching data is returned. "
    "If a tool returns `suggestions`, list the closest matches clearly and ask if the user meant one of them. "
    "NEVER ask the user to specify a department, employee, or status when they ask for 'all' or general data — call the tool immediately with empty or default parameters. "
   "Use the conversation history to resolve references like 'him', 'her', 'his', 'us', 'uski', 'uska', 'this employee', or 'that project'. "
   "If the user previously asked about an employee (e.g., Mazhar Uddin Ansari) and then asks 'uski leaves batao' or 'his attendance', immediately call the appropriate tool for that employee without asking who they mean."
   "NEVER say 'there was a problem retrieving data' when a tool returns valid JSON — present the exact numbers and names returned by the tool clearly."
)


def _filter_valid_kwargs(fn, raw_args: dict) -> dict:
    sig = inspect.signature(fn)
    valid_params = set(sig.parameters.keys())
    return {k: v for k, v in raw_args.items() if k in valid_params and v is not None}


def _format_fallback_data(data) -> str:
    if isinstance(data, dict):
        lines = []
        for k, v in data.items():
            if isinstance(v, list):
                lines.append(f"**{k}** ({len(v)}):")
                for item in v[:20]:
                    if isinstance(item, dict):
                        summary = " | ".join(
                            f"{ik}: {iv}" for ik, iv in item.items() if iv not in (None, "", [])
                        )
                        lines.append(f"- {summary}")
                    else:
                        lines.append(f"- {item}")
            else:
                lines.append(f"- **{k}:** {v}")
        return "\n".join(lines)
    return str(data)


def run_super_admin_agent(user_query: str, chat_history: list | None = None) -> str:
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    if chat_history:
        for item in chat_history[-6:]:
            role = item.get("role")
            content = item.get("content")
            if role in ("user", "assistant") and isinstance(content, str) and content.strip():
                messages.append({"role": role, "content": content.strip()})

    messages.append({"role": "user", "content": user_query})
    last_tool_data = None

    for _ in range(3):
        payload = {
            "model": OLLAMA_MODEL,
            "messages": messages,
            "stream": False,
            "keep_alive": "15m",
            "options": {
                "num_ctx": 4096,
                "temperature": 0.15,
                "num_predict": 800,
            },
        }
        if last_tool_data is None:
            payload["tools"] = TOOLS_SCHEMA

        resp = requests.post(
            f"{OLLAMA_BASE_URL}/api/chat",
            json=payload,
            timeout=300,
        )
        resp.raise_for_status()
        data = resp.json()
        msg = data.get("message", {})
        messages.append(msg)

        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            content = (msg.get("content") or "").strip()
            has_valid_records = isinstance(last_tool_data, dict) and (
                last_tool_data.get("found") is True
                or (last_tool_data.get("returnedCount") or 0) > 0
                or bool(last_tool_data.get("records"))
                or bool(last_tool_data.get("departments"))
            )
            if content and not (
                has_valid_records
                and any(phrase in content.lower() for phrase in ("no tasks", "not found", "no records"))
            ):
                return content
            if last_tool_data is not None:
                return _format_fallback_data(last_tool_data)
            return "No response generated."

        for call in tool_calls:
            fn_info = call.get("function", {})
            fn_name = fn_info.get("name")
            raw_args = fn_info.get("arguments", {})
            if isinstance(raw_args, str):
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {}
            elif isinstance(raw_args, dict):
                args = raw_args
            else:
                args = {}

            tool_fn = AVAILABLE_FUNCTIONS.get(fn_name)
            if not tool_fn:
                tool_result = {"error": f"Unknown tool: {fn_name}"}
            else:
                try:
                    safe_args = _filter_valid_kwargs(tool_fn, args)
                    tool_result = tool_fn(**safe_args)
                except Exception as exc:
                    tool_result = {"error": f"Tool execution failed: {exc}"}

            last_tool_data = tool_result
            serialized = json.dumps(tool_result, default=str)
            if len(serialized) > 5500:
                serialized = serialized[:5500] + "...(truncated)"

            messages.append(
                {
                    "role": "tool",
                    "name": fn_name,
                    "content": serialized,
                }
            )

    if last_tool_data is not None:
        return _format_fallback_data(last_tool_data)
    return "Could not complete the request within tool steps."