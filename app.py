import os
import uuid
from pathlib import Path

from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, abort, send_from_directory,
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

import db
from auth import current_user, login_required, role_required


BASE_DIR = Path(__file__).parent
UPLOAD_DIR = BASE_DIR / "uploads"
ALLOWED_MIME = {"image/png", "image/jpeg", "image/webp", "image/gif"}
EXT_BY_MIME = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
MAX_FILES_PER_COMPLAINT = 5
CATEGORIES = ["workload", "interpersonal", "tools", "environment", "management", "other"]
SEVERITIES = ["low", "medium", "high"]
STATUSES = ["new", "acknowledged", "in_progress", "resolved"]


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-secret-change-me"),
        DATABASE=str(BASE_DIR / "app.db"),
        MAX_CONTENT_LENGTH=25 * 1024 * 1024,  # 5 MB * 5 files = 25 MB cap
    )
    UPLOAD_DIR.mkdir(exist_ok=True)
    db.register(app)
    db.init_db(app)

    app.jinja_env.globals["current_user"] = current_user
    app.jinja_env.globals["CATEGORIES"] = CATEGORIES
    app.jinja_env.globals["SEVERITIES"] = SEVERITIES
    app.jinja_env.globals["STATUSES"] = STATUSES

    register_routes(app)
    return app


def register_routes(app: Flask) -> None:

    @app.route("/")
    def index():
        user = current_user()
        if user is None:
            return redirect(url_for("login"))
        if user["role"] == "lead":
            return redirect(url_for("inbox"))
        return redirect(url_for("my_complaints"))

    # ---- auth ----------------------------------------------------------
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            display_name = request.form.get("display_name", "").strip()
            password = request.form.get("password", "")
            if not email or not display_name or not password:
                flash("All fields are required.", "error")
            elif len(password) < 6:
                flash("Password must be at least 6 characters.", "error")
            else:
                conn = db.get_db()
                try:
                    conn.execute(
                        "INSERT INTO users (email, display_name, password_hash, role) "
                        "VALUES (?, ?, ?, 'member')",
                        (email, display_name, generate_password_hash(password)),
                    )
                    conn.commit()
                    flash("Account created. Please sign in.", "success")
                    return redirect(url_for("login"))
                except Exception:
                    flash("That email is already registered.", "error")
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            row = db.get_db().execute(
                "SELECT id, password_hash, role FROM users WHERE email = ?",
                (email,),
            ).fetchone()
            if row and check_password_hash(row["password_hash"], password):
                session.clear()
                session["user_id"] = row["id"]
                session["role"] = row["role"]
                return redirect(url_for("index"))
            flash("Invalid email or password.", "error")
        return render_template("login.html")

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("login"))

    # ---- member: submit + view own ------------------------------------
    @app.route("/submit", methods=["GET", "POST"])
    @login_required
    def submit():
        if request.method == "POST":
            user = current_user()
            title = request.form.get("title", "").strip()
            body = request.form.get("body", "").strip()
            category = request.form.get("category", "")
            severity = request.form.get("severity", "")
            is_anonymous = 1 if request.form.get("anonymous") == "on" else 0

            if not title:
                flash("Title is required.", "error")
                return render_template("submit.html")
            if category not in CATEGORIES:
                flash("Pick a valid category.", "error")
                return render_template("submit.html")
            if severity not in SEVERITIES:
                flash("Pick a valid severity.", "error")
                return render_template("submit.html")

            files = request.files.getlist("attachments")
            pasted = request.files.getlist("pasted")
            entries = [(f, "upload") for f in files if f and f.filename] + \
                      [(f, "paste") for f in pasted if f and f.filename]
            if len(entries) > MAX_FILES_PER_COMPLAINT:
                flash(f"At most {MAX_FILES_PER_COMPLAINT} attachments per complaint.", "error")
                return render_template("submit.html")

            saved = []
            for fs, source in entries:
                mime = (fs.mimetype or "").lower()
                if mime not in ALLOWED_MIME:
                    flash(f"Unsupported file type: {mime or 'unknown'}.", "error")
                    return render_template("submit.html")
                ext = EXT_BY_MIME[mime]
                fname = f"{uuid.uuid4().hex}{ext}"
                fs.save(UPLOAD_DIR / fname)
                saved.append((fname, mime, source))

            conn = db.get_db()
            cur = conn.execute(
                "INSERT INTO complaints "
                "(submitter_id, is_anonymous, category, severity, title, body) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (user["id"], is_anonymous, category, severity, title, body),
            )
            complaint_id = cur.lastrowid
            for fname, mime, source in saved:
                conn.execute(
                    "INSERT INTO complaint_attachments "
                    "(complaint_id, file_path, mime_type, source) "
                    "VALUES (?, ?, ?, ?)",
                    (complaint_id, fname, mime, source),
                )
            conn.commit()

            if is_anonymous:
                flash("Anonymous complaint submitted. You will not see status updates.", "success")
                return redirect(url_for("submit"))
            flash("Complaint submitted.", "success")
            return redirect(url_for("my_complaints"))

        return render_template("submit.html")

    @app.route("/mine")
    @login_required
    def my_complaints():
        user = current_user()
        rows = db.get_db().execute(
            "SELECT id, title, category, severity, status, created_at "
            "FROM complaints WHERE submitter_id = ? AND is_anonymous = 0 "
            "ORDER BY created_at DESC",
            (user["id"],),
        ).fetchall()
        return render_template("my_complaints.html", complaints=rows)

    # ---- lead: inbox + detail + trends --------------------------------
    @app.route("/inbox")
    @role_required("lead")
    def inbox():
        f_status = request.args.get("status", "")
        f_category = request.args.get("category", "")
        f_severity = request.args.get("severity", "")

        sql = (
            "SELECT c.id, c.title, c.category, c.severity, c.status, c.created_at, "
            "       c.is_anonymous, u.display_name AS submitter_name "
            "FROM complaints c LEFT JOIN users u ON u.id = c.submitter_id "
            "WHERE 1=1"
        )
        params = []
        if f_status in STATUSES:
            sql += " AND c.status = ?"
            params.append(f_status)
        if f_category in CATEGORIES:
            sql += " AND c.category = ?"
            params.append(f_category)
        if f_severity in SEVERITIES:
            sql += " AND c.severity = ?"
            params.append(f_severity)
        sql += " ORDER BY CASE c.severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, c.created_at DESC"

        rows = db.get_db().execute(sql, params).fetchall()
        return render_template(
            "inbox.html",
            complaints=rows,
            f_status=f_status, f_category=f_category, f_severity=f_severity,
        )

    @app.route("/complaint/<int:complaint_id>", methods=["GET", "POST"])
    @login_required
    def complaint_detail(complaint_id):
        user = current_user()
        conn = db.get_db()
        row = conn.execute(
            "SELECT c.*, u.display_name AS submitter_name "
            "FROM complaints c LEFT JOIN users u ON u.id = c.submitter_id "
            "WHERE c.id = ?",
            (complaint_id,),
        ).fetchone()
        if row is None:
            abort(404)

        # ACL: lead sees all; member only sees own non-anonymous complaints.
        if user["role"] != "lead":
            if row["is_anonymous"] or row["submitter_id"] != user["id"]:
                abort(403)

        if request.method == "POST":
            if user["role"] != "lead":
                abort(403)
            new_status = request.form.get("new_status", "")
            note = request.form.get("note", "").strip()
            if new_status not in STATUSES:
                flash("Invalid status.", "error")
            elif not note:
                flash("Action note is required when changing status.", "error")
            else:
                conn.execute(
                    "INSERT INTO actions (complaint_id, author_id, new_status, note) "
                    "VALUES (?, ?, ?, ?)",
                    (complaint_id, user["id"], new_status, note),
                )
                conn.execute(
                    "UPDATE complaints SET status = ? WHERE id = ?",
                    (new_status, complaint_id),
                )
                conn.commit()
                flash("Action recorded.", "success")
                return redirect(url_for("complaint_detail", complaint_id=complaint_id))

        attachments = conn.execute(
            "SELECT id, file_path, mime_type, source FROM complaint_attachments "
            "WHERE complaint_id = ? ORDER BY id",
            (complaint_id,),
        ).fetchall()
        actions = conn.execute(
            "SELECT a.new_status, a.note, a.created_at, u.display_name "
            "FROM actions a JOIN users u ON u.id = a.author_id "
            "WHERE a.complaint_id = ? ORDER BY a.created_at ASC",
            (complaint_id,),
        ).fetchall()

        return render_template(
            "complaint.html",
            complaint=row,
            attachments=attachments,
            actions=actions,
        )

    @app.route("/uploads/<path:filename>")
    @login_required
    def uploads(filename):
        # ACL: only lead, or the original submitter, may see an attachment.
        user = current_user()
        safe_name = secure_filename(filename)
        if safe_name != filename:
            abort(404)
        row = db.get_db().execute(
            "SELECT c.submitter_id, c.is_anonymous "
            "FROM complaint_attachments a JOIN complaints c ON c.id = a.complaint_id "
            "WHERE a.file_path = ?",
            (filename,),
        ).fetchone()
        if row is None:
            abort(404)
        if user["role"] != "lead":
            if row["is_anonymous"] or row["submitter_id"] != user["id"]:
                abort(403)
        return send_from_directory(UPLOAD_DIR, filename)

    @app.route("/trends")
    @role_required("lead")
    def trends():
        conn = db.get_db()
        by_category = {r["category"]: r["n"] for r in conn.execute(
            "SELECT category, COUNT(*) AS n FROM complaints GROUP BY category"
        )}
        by_severity = {r["severity"]: r["n"] for r in conn.execute(
            "SELECT severity, COUNT(*) AS n FROM complaints GROUP BY severity"
        )}
        recent_status = {r["status"]: r["n"] for r in conn.execute(
            "SELECT status, COUNT(*) AS n FROM complaints "
            "WHERE created_at >= datetime('now','-90 days') GROUP BY status"
        )}

        # Average hours from creation to first 'acknowledged' and to 'resolved'.
        avg_ack = conn.execute(
            "SELECT AVG((julianday(a.created_at) - julianday(c.created_at)) * 24) AS hrs "
            "FROM complaints c JOIN actions a ON a.complaint_id = c.id "
            "WHERE a.new_status = 'acknowledged' "
            "AND a.id = (SELECT MIN(id) FROM actions WHERE complaint_id = c.id "
            "            AND new_status = 'acknowledged')"
        ).fetchone()["hrs"]
        avg_res = conn.execute(
            "SELECT AVG((julianday(a.created_at) - julianday(c.created_at)) * 24) AS hrs "
            "FROM complaints c JOIN actions a ON a.complaint_id = c.id "
            "WHERE a.new_status = 'resolved' "
            "AND a.id = (SELECT MIN(id) FROM actions WHERE complaint_id = c.id "
            "            AND new_status = 'resolved')"
        ).fetchone()["hrs"]

        # Backfill zero buckets so charts always render every label.
        cat_labels = CATEGORIES
        cat_values = [by_category.get(c, 0) for c in cat_labels]
        sev_labels = SEVERITIES
        sev_values = [by_severity.get(s, 0) for s in sev_labels]
        status_labels = STATUSES
        status_values = [recent_status.get(s, 0) for s in status_labels]

        return render_template(
            "trends.html",
            cat_labels=cat_labels, cat_values=cat_values,
            sev_labels=sev_labels, sev_values=sev_values,
            status_labels=status_labels, status_values=status_values,
            avg_ack_hours=round(avg_ack, 1) if avg_ack is not None else None,
            avg_res_hours=round(avg_res, 1) if avg_res is not None else None,
            total=sum(by_category.values()),
        )

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template("error.html", code=403, message="You don't have access to that page."), 403

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("error.html", code=404, message="Not found."), 404

    @app.errorhandler(413)
    def too_large(_e):
        flash("Attachments are too large (5 MB per file, 5 files max).", "error")
        return redirect(url_for("submit"))


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
