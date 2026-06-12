"""Aladdin — single-page Flask web app.

One route ("/") renders a dashboard landing page. All data is hardcoded here
and passed into the Jinja template. No database, API, or auth.
"""
import logging
import os
import sys

import flask.cli
from flask import Flask, render_template

app = Flask(__name__)

# Quiet the default dev-server output so we can show our own clean banner:
#   - Werkzeug's request logs + "Running on" / reloader / dev-server warning.
logging.getLogger("werkzeug").setLevel(logging.ERROR)
#   - Flask's "Serving Flask app / Debug mode" startup banner.
flask.cli.show_server_banner = lambda *args, **kwargs: None

# --- Hardcoded page data -------------------------------------------------

USER = {"name": "Priya", "role": "Platform admin"}

KPIS = [
    {"label": "My modules", "value": "4", "icon": "ti-stack-2"},
    {"label": "Active agents", "value": "11", "icon": "ti-robot"},
    {"label": "Pending requests", "value": "3", "icon": "ti-clock"},
    {"label": "Runs · 30d", "value": "1,284", "icon": "ti-activity"},
]

MODULES = [
    {
        "name": "Procurement",
        "subtitle": "Supply chain",
        "description": "Sourcing, vendor screening & PO drafting.",
        "icon": "ti-shopping-cart",
        "tint": "blue",
        "status": "Active",
    },
    {
        "name": "Sales",
        "subtitle": "Revenue",
        "description": "Pipeline insights, quotes & CRM lookups.",
        "icon": "ti-trending-up",
        "tint": "teal",
        "status": "Active",
    },
    {
        "name": "Marketing",
        "subtitle": "Growth",
        "description": "Campaign copy, content & channel analytics.",
        "icon": "ti-speakerphone",
        "tint": "pink",
        "status": "Beta",
    },
    {
        "name": "People & HR",
        "subtitle": "Operations",
        "description": "Policy Q&A, onboarding & helpdesk triage.",
        "icon": "ti-users",
        "tint": "purple",
        "status": "Active",
    },
    {
        "name": "Finance",
        "subtitle": "Controlling",
        "description": "Invoice parsing, reporting & forecasts.",
        "icon": "ti-receipt",
        "tint": "amber",
        "status": "No access",
    },
    {
        "name": "Legal",
        "subtitle": "Contracts",
        "description": "Clause search & contract review assistant.",
        "icon": "ti-gavel",
        "tint": "cyan",
        "status": "No access",
    },
]

REQUESTS = [
    {"who": "A. Khan", "target": "Finance agent"},
    {"who": "M. Devi", "target": "Legal agent"},
]

NAV_WORKSPACE = [
    {"label": "Dashboard", "icon": "ti-layout-grid", "active": True},
    {"label": "My agents", "icon": "ti-robot", "active": False},
    {"label": "Activity", "icon": "ti-history", "active": False},
    {"label": "Knowledge", "icon": "ti-database", "active": False},
]

NAV_ADMIN = [
    {"label": "Access control", "icon": "ti-shield-lock", "active": False},
    {"label": "Users & roles", "icon": "ti-users", "active": False},
    {"label": "Module registry", "icon": "ti-apps", "active": False},
    {"label": "Audit logs", "icon": "ti-file-search", "active": False},
]


@app.route("/")
def home():
    return render_template(
        "index.html",
        app_name="Aladdin",
        user=USER,
        kpis=KPIS,
        modules=MODULES,
        requests=REQUESTS,
        nav_workspace=NAV_WORKSPACE,
        nav_admin=NAV_ADMIN,
    )


HOST = "127.0.0.1"
PORT = 5000
DEBUG = True
URL = f"http://localhost:{PORT}"


def _setup_console():
    """Enable ANSI colors and UTF-8 output so the banner renders on Windows."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
        except Exception:
            pass


def print_banner():
    """Render a clean, AI-styled startup banner with the local URL."""
    _setup_console()

    R = "\033[0m"
    B = "\033[1m"
    WHITE = "\033[38;2;248;250;252m"
    DIM = "\033[38;2;100;116;139m"
    GREEN = "\033[38;2;34;197;94m"
    ACCENT = "\033[38;2;79;124;255m"

    def grad(t):
        # Interpolate the brand gradient #4F7CFF -> #8B5CF6 down the left bar.
        a, b = (79, 124, 255), (139, 92, 246)
        r, g, bl = (round(a[i] + (b[i] - a[i]) * t) for i in range(3))
        return f"\033[38;2;{r};{g};{bl}m"

    rows = [
        "",
        f"{B}{ACCENT}◆{R}  {B}{WHITE}A L A D D I N{R}    {DIM}Enterprise AI Hub{R}",
        "",
        f"{GREEN}●{R} {WHITE}running{R}      {DIM}Local{R}   {B}{ACCENT}{URL}{R}",
        f"{DIM}mode{R} development     {DIM}·     press Ctrl+C to stop{R}",
        "",
    ]

    lines = ["\n"]
    n = len(rows)
    for i, content in enumerate(rows):
        bar = f"{grad(i / (n - 1))}▌{R}"
        lines.append(f"   {bar}  {content}" if content else f"   {bar}")
    lines.append("")
    print("\n".join(lines), flush=True)


if __name__ == "__main__":
    # Under the reloader the script runs twice; only the worker process
    # (WERKZEUG_RUN_MAIN) actually serves — print the banner there once.
    if not DEBUG or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        print_banner()
    app.run(host=HOST, port=PORT, debug=DEBUG, load_dotenv=False)
