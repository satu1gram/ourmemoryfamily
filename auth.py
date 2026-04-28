from functools import wraps
from flask import session, redirect, url_for, flash, abort

from db import get_db


def current_user():
    user_id = session.get("user_id")
    if user_id is None:
        return None
    row = get_db().execute(
        "SELECT id, email, display_name, role FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    return row


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("user_id") is None:
            flash("Please sign in first.", "info")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(role):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if session.get("role") != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator
