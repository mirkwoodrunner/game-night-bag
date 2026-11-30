import hmac
import time
from collections import deque
from threading import Lock

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for

bp = Blueprint("auth", __name__)

MAX_FAILURES = 10
WINDOW_SECONDS = 15 * 60
PUBLIC_ENDPOINTS = {"auth.login", "healthz", "static", "views.manifest", "views.favicon"}

# In-memory, so it resets on restart. Fine for one user and one gunicorn worker.
_failures = deque()
_lock = Lock()


def _prune(now):
    while _failures and now - _failures[0] > WINDOW_SECONDS:
        _failures.popleft()


def is_locked_out(now=None):
    now = time.time() if now is None else now
    with _lock:
        _prune(now)
        return len(_failures) >= MAX_FAILURES


def record_failure(now=None):
    with _lock:
        _failures.append(time.time() if now is None else now)


def reset_failures():
    with _lock:
        _failures.clear()


def check_password(given):
    expected = current_app.config["APP_PASSWORD"]
    if not expected:
        return False  # never allow login with an empty password
    return hmac.compare_digest(given.encode(), expected.encode())


def require_login():
    if request.endpoint in PUBLIC_ENDPOINTS:
        return None
    if request.endpoint and request.endpoint.startswith("import_api."):
        return None  # checked with IMPORT_KEY in app/import_api.py
    if session.get("logged_in"):
        return None
    return redirect(url_for("auth.login", next=request.path))


def _safe_next(target):
    # Only allow local paths, so the login page can't redirect off-site.
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("views.home")


@bp.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if is_locked_out():
            error = "Too many failed attempts. Try again in 15 minutes."
        elif check_password(request.form.get("password", "")):
            session.clear()
            session["logged_in"] = True
            session.permanent = True
            return redirect(_safe_next(request.args.get("next")))
        else:
            record_failure()
            error = "Wrong password."
    status = 429 if error and error.startswith("Too many") else 200
    return render_template("login.html", error=error), status


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
