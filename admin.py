"""Staff area: login, dashboard with analytics + map, ticket management.
Admins see every complaint. Department staff only see their own department."""
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for)
from werkzeug.security import check_password_hash

import db
import images
from ai import classifier

admin_bp = Blueprint("admin", __name__, url_prefix="/staff")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user"):
            return redirect(url_for("admin.login"))
        return view(*args, **kwargs)
    return wrapped


def scope():
    """SQL fragment limiting what the logged-in person may see."""
    user = session["user"]
    if user["role"] == "admin":
        return "1=1", []
    return "department = ?", [user["department"]]


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        row = db.get_db().execute("SELECT * FROM users WHERE username=?",
                                  (request.form.get("username", "").strip(),)).fetchone()
        if row and check_password_hash(row["password_hash"], request.form.get("password", "")):
            session["user"] = {"id": row["id"], "username": row["username"],
                               "role": row["role"], "department": row["department"]}
            return redirect(url_for("admin.dashboard"))
        flash("Wrong username or password.", "error")
    return render_template("login.html")


@admin_bp.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("home"))


@admin_bp.route("/")
@login_required
def dashboard():
    """Overview: headline numbers, what needs attention, category chart."""
    where, params = scope()
    conn = db.get_db()

    def count(extra="1=1"):
        return conn.execute(f"SELECT COUNT(*) FROM complaints WHERE {where} AND {extra}", params).fetchone()[0]

    stats = {"total": count(), "open": count("status='Submitted'"), "progress": count("status='In Progress'"),
             "resolved": count("status='Resolved'"),
             "urgent": count("status!='Resolved' AND priority IN ('Critical','High')"),
             "review": count("status!='Resolved' AND category_confidence < 0.5")}
    urgent = conn.execute(f"SELECT * FROM complaints WHERE {where} AND status != 'Resolved' AND priority IN ('Critical','High') "
                          "ORDER BY CASE priority WHEN 'Critical' THEN 0 ELSE 1 END, id DESC LIMIT 6", params).fetchall()
    by_cat = conn.execute(f"SELECT category, COUNT(*) n FROM complaints WHERE {where} GROUP BY category ORDER BY n DESC", params).fetchall()
    return render_template("dashboard.html", stats=stats, urgent=urgent, by_cat=by_cat)


@admin_bp.route("/complaints")
@login_required
def complaints():
    where, params = scope()
    q = request.args.get("q", "").strip()
    flt = {k: request.args.get(k, "") for k in ("status", "category", "priority")}
    sql, args = f"SELECT * FROM complaints WHERE {where}", list(params)
    if q:
        sql += " AND (ticket_id LIKE ? OR description LIKE ? OR address LIKE ?)"
        args += [f"%{q}%"] * 3
    for col, val in flt.items():
        if val:
            sql += f" AND {col} = ?"
            args.append(val)
    conn = db.get_db()
    rows = conn.execute(sql + " ORDER BY CASE priority WHEN 'Critical' THEN 0 WHEN 'High' THEN 1 "
                              "WHEN 'Medium' THEN 2 ELSE 3 END, id DESC", args).fetchall()
    linked = dict(conn.execute("SELECT duplicate_of, COUNT(*) FROM complaints WHERE duplicate_of IS NOT NULL "
                               "GROUP BY duplicate_of").fetchall())
    return render_template("complaints.html", rows=rows, linked=linked, q=q, flt=flt,
                           categories=classifier.categories(), statuses=db.STATUSES)


@admin_bp.route("/map")
@login_required
def map_view():
    where, params = scope()
    rows = db.get_db().execute(f"SELECT ticket_id, category, priority, lat, lng FROM complaints "
                               f"WHERE {where} AND lat IS NOT NULL AND status != 'Resolved'", params).fetchall()
    pins = [{"t": r["ticket_id"], "c": r["category"], "p": r["priority"], "lat": r["lat"], "lng": r["lng"]} for r in rows]
    return render_template("map.html", pins=pins)


def get_ticket_or_404(ticket_id):
    where, params = scope()
    row = db.get_db().execute(f"SELECT * FROM complaints WHERE ticket_id=? AND {where}",
                              [ticket_id] + params).fetchone()
    if row is None:
        abort(404, "Complaint not found or not in your department.")
    return row


@admin_bp.route("/ticket/<ticket_id>")
@login_required
def ticket(ticket_id):
    c = get_ticket_or_404(ticket_id)
    conn = db.get_db()
    history = conn.execute("SELECT * FROM status_history WHERE ticket_id=? ORDER BY id", (ticket_id,)).fetchall()
    linked = conn.execute("SELECT ticket_id FROM complaints WHERE duplicate_of=?", (ticket_id,)).fetchall()
    assigned = {r[0] for r in conn.execute("SELECT resource_id FROM assignments WHERE ticket_id=?", (ticket_id,))}
    pool = conn.execute("SELECT * FROM resources WHERE department=? AND (available=1 OR id IN "
                        "(SELECT resource_id FROM assignments WHERE ticket_id=?)) ORDER BY kind, name",
                        (c["department"], ticket_id)).fetchall()
    return render_template("admin_ticket.html", c=c, history=history, linked=linked, pool=pool, assigned=assigned,
                           statuses=db.STATUSES, departments=sorted(set(db.DEPARTMENTS.values())),
                           categories=classifier.categories())


@admin_bp.post("/ticket/<ticket_id>/update")
@login_required
def update(ticket_id):
    c = get_ticket_or_404(ticket_id)
    conn = db.get_db()
    status = request.form.get("status", "")
    note = request.form.get("note", "").strip()[:300]
    department = request.form.get("department", c["department"])
    category = request.form.get("category", c["category"])
    if status not in db.STATUSES:
        abort(400, "Invalid status.")
    is_admin = session["user"]["role"] == "admin"
    if not is_admin or department not in db.DEPARTMENTS.values():
        department = c["department"]  # only admins may reassign departments
    if not is_admin or category not in classifier.categories():
        category = c["category"]  # only admins may correct the AI's category
    category_fixed = category != c["category"]
    if category_fixed:
        department = db.DEPARTMENTS.get(category, department)  # department follows the corrected category

    # completion photo: required before a complaint can be marked Resolved
    completion = images.save_image(request.files.get("completion"), current_app.config["UPLOAD_DIR"])
    if status == "Resolved" and not (completion or c["completion_image"]):
        flash("Please upload a completion photo before marking this complaint as resolved.", "error")
        return redirect(url_for("admin.ticket", ticket_id=ticket_id))

    # crew / vehicle assignment (only resources of the complaint's department are accepted)
    old = {r[0] for r in conn.execute("SELECT resource_id FROM assignments WHERE ticket_id=?", (ticket_id,))}
    names = dict(conn.execute("SELECT id, name FROM resources WHERE department=?", (department,)).fetchall())
    asked = {int(x) for x in request.form.getlist("resources") if x.isdigit()}
    chosen = (asked & set(names)) if department == c["department"] else set()  # a department move clears the team
    parts = [note] if note else []
    if category_fixed:
        parts.append("Category corrected to " + category)
    if department != c["department"]:
        parts.append(f"Moved to {department}")
    if chosen != old:
        conn.execute("DELETE FROM assignments WHERE ticket_id=?", (ticket_id,))
        conn.executemany("INSERT INTO assignments (ticket_id, resource_id) VALUES (?,?)", [(ticket_id, i) for i in chosen])
        parts.append("Assigned: " + ", ".join(sorted(names[i] for i in chosen)) if chosen else "Assignment cleared")
    if completion:
        parts.append("Completion photo added")
    conn.execute("UPDATE complaints SET status=?, department=?, category=?, completion_image=COALESCE(?, completion_image), "
                 "updated_at=? WHERE ticket_id=?", (status, department, category, completion, db.now(), ticket_id))
    if parts or status != c["status"]:
        conn.execute("INSERT INTO status_history (ticket_id, status, note, at) VALUES (?,?,?,?)",
                     (ticket_id, status, "; ".join(parts) or "Status updated", db.now()))
    if category_fixed:
        classifier.add_feedback(c["description"], category)  # the AI learns from the correction
    conn.commit()
    flash("Complaint updated.", "success")
    return redirect(url_for("admin.ticket", ticket_id=ticket_id))


@admin_bp.route("/resources", methods=["GET", "POST"])
@login_required
def resources():
    if session["user"]["role"] != "admin":
        abort(404, "Only administrators can manage resources.")
    conn = db.get_db()
    if request.method == "POST":
        name, kind = request.form.get("name", "").strip()[:60], request.form.get("kind", "")
        department = request.form.get("department", "")
        if name and kind in ("Crew", "Vehicle") and department in db.DEPARTMENTS.values():
            conn.execute("INSERT INTO resources (name, kind, department) VALUES (?,?,?)", (name, kind, department))
            conn.commit()
            flash(f"Added {name}.", "success")
        else:
            flash("Please enter a name, a type and a department.", "error")
        return redirect(url_for("admin.resources"))
    rows = conn.execute("SELECT r.*, (SELECT COUNT(*) FROM assignments a JOIN complaints c ON c.ticket_id = a.ticket_id "
                        "WHERE a.resource_id = r.id AND c.status != 'Resolved') AS open_jobs FROM resources r "
                        "ORDER BY department, kind, name").fetchall()
    return render_template("resources.html", rows=rows, departments=sorted(set(db.DEPARTMENTS.values())))


@admin_bp.post("/resources/<int:resource_id>/toggle")
@login_required
def toggle_resource(resource_id):
    if session["user"]["role"] != "admin":
        abort(404)
    conn = db.get_db()
    conn.execute("UPDATE resources SET available = 1 - available WHERE id=?", (resource_id,))
    conn.commit()
    return redirect(url_for("admin.resources"))
