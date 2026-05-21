from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from PIL import Image
import sqlite3
import os
import uuid
from datetime import datetime
import time

app = Flask(__name__)
app.secret_key = 'college_secret_key'

UPLOAD_FOLDER = 'uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024 # Limit to 2MB

DATABASE = 'database.db'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    if not os.path.exists(UPLOAD_FOLDER):
        os.makedirs(UPLOAD_FOLDER)

    conn = get_db_connection()

    conn.execute("""
    CREATE TABLE IF NOT EXISTS complaints (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        complaint_id TEXT,
        student_name TEXT,
        anonymous INTEGER,
        department TEXT,
        title TEXT,
        description TEXT,
        image_path TEXT,
        status TEXT,
        admin_remark TEXT,
        created_at TEXT
    )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS complaint_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        complaint_id TEXT,
        status TEXT,
        remark TEXT,
        updated_at TEXT
    )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS admin (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        password TEXT
    )
    """)

    admin = conn.execute("SELECT * FROM admin").fetchone()

    if not admin:
        hashed_pw = generate_password_hash("admin123")
        conn.execute(
            "INSERT INTO admin (username, password) VALUES (?, ?)",
            ("admin", hashed_pw)
        )

    conn.commit()
    conn.close()

init_db()

def generate_complaint_id():
    return f"CMP-{str(uuid.uuid4())[:8].upper()}"

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/submit", methods=["GET", "POST"])
def submit():
    if request.method == "POST":

        anonymous = 1 if request.form.get("anonymous") else 0
        student_name = request.form.get("student_name")
        if anonymous:
            student_name = "Anonymous User"
            
        # Backend Validation
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        department = request.form.get("department")

        if not title or not description or not department:
            flash("Please fill all required fields.", "danger")
            return redirect(url_for("submit"))

        image = request.files.get("image")
        image_path = ""

        if image and image.filename and allowed_file(image.filename):
            # Prevent overwriting by using UUID prefix
            filename = f"{uuid.uuid4().hex}_{secure_filename(image.filename)}"
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)

            # Resize and compress image
            img = Image.open(image)
            img.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            img.save(save_path, optimize=True, quality=75)

            image_path = save_path.replace("\\", "/") # Ensure web-compatible slashes

        complaint_id = generate_complaint_id()

        conn = get_db_connection()

        conn.execute("""
        INSERT INTO complaints (
            complaint_id,
            student_name,
            anonymous,
            department,
            title,
            description,
            image_path,
            status,
            admin_remark,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            complaint_id,
            student_name,
            anonymous,
            department,
            title,
            description,
            image_path,
            "Pending",
            "",
            datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))

        # Log initial state
        conn.execute("""
        INSERT INTO complaint_logs (complaint_id, status, remark, updated_at)
        VALUES (?, ?, ?, ?)
        """, (complaint_id, "Pending", "Complaint submitted by student.", 
              datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

        conn.commit()
        conn.close()

        flash(complaint_id, "complaint_id")

        return redirect(url_for("submit"))

    return render_template("submit.html")

@app.route("/track", methods=["GET", "POST"])
def track():

    complaint = None
    logs = []

    if request.method == "POST":

        complaint_id = request.form.get("complaint_id")

        conn = get_db_connection()

        complaint = conn.execute(
            "SELECT * FROM complaints WHERE complaint_id = ?",
            (complaint_id,)
        ).fetchone()

        if complaint:
            logs = conn.execute(
                "SELECT * FROM complaint_logs WHERE complaint_id = ? ORDER BY id DESC",
                (complaint_id,)
            ).fetchall()

        conn.close()

    return render_template("track.html", complaint=complaint, logs=logs)

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():

    if request.method == "POST":

        username = request.form.get("username")
        password = request.form.get("password")

        conn = get_db_connection()

        admin = conn.execute(
            "SELECT * FROM admin WHERE username = ?",
            (username,)
        ).fetchone()

        conn.close()

        if admin and check_password_hash(admin['password'], password):
            session["admin"] = username
            return redirect(url_for("dashboard"))

        flash("Invalid Username or Password", "danger")

    return render_template("admin_login.html")

@app.route("/dashboard")
def dashboard():

    if "admin" not in session:
        return redirect(url_for("admin_login"))

    search = request.args.get('search', '')
    status_filter = request.args.get('status', '')

    conn = get_db_connection()
    
    query = "SELECT * FROM complaints WHERE 1=1"
    params = []
    
    if search:
        query += " AND (complaint_id LIKE ? OR title LIKE ?)"
        params.extend([f'%{search}%', f'%{search}%'])
    if status_filter:
        query += " AND status = ?"
        params.append(status_filter)
        
    query += " ORDER BY id DESC"
    complaints = conn.execute(query, params).fetchall()

    # Analytics counts
    stats = {
        'total': conn.execute("SELECT COUNT(*) FROM complaints").fetchone()[0],
        'pending': conn.execute("SELECT COUNT(*) FROM complaints WHERE status='Pending'").fetchone()[0],
        'resolved': conn.execute("SELECT COUNT(*) FROM complaints WHERE status='Resolved'").fetchone()[0],
        'in_progress': conn.execute("SELECT COUNT(*) FROM complaints WHERE status='In Progress'").fetchone()[0]
    }

    # Escalation Logic: Non-resolved items > 7 days old
    processed_complaints = []
    for c in complaints:
        comp_dict = dict(c)
        created_date = datetime.strptime(c['created_at'], "%Y-%m-%d %H:%M:%S")
        days_old = (datetime.now() - created_date).days
        comp_dict['is_escalated'] = days_old > 7 and c['status'] != 'Resolved'
        processed_complaints.append(comp_dict)

    conn.close()
    return render_template("dashboard.html", complaints=processed_complaints, stats=stats)

@app.route("/update/<int:id>", methods=["POST"])
def update(id):

    status = request.form.get("status")
    admin_remark = request.form.get("admin_remark")

    conn = get_db_connection()

    # Get public complaint_id for logging
    complaint = conn.execute("SELECT complaint_id FROM complaints WHERE id = ?", (id,)).fetchone()
    
    conn.execute(
        "UPDATE complaints SET status = ?, admin_remark = ? WHERE id = ?",
        (status, admin_remark, id)
    )

    # Add entry to history log
    conn.execute("""
    INSERT INTO complaint_logs (complaint_id, status, remark, updated_at)
    VALUES (?, ?, ?, ?)
    """, (complaint['complaint_id'], status, admin_remark, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

    conn.commit()
    conn.close()
    flash("Status updated successfully", "success")

    return redirect(url_for("dashboard"))

@app.route("/delete/<int:id>")
def delete_complaint(id):
    if "admin" not in session:
        return redirect(url_for("admin_login"))
    
    conn = get_db_connection()
    
    # Get the image path before deleting the complaint record
    complaint = conn.execute("SELECT image_path FROM complaints WHERE id = ?", (id,)).fetchone()
    if complaint and complaint['image_path']:
        image_path = complaint['image_path']
        if os.path.exists(image_path):
            os.remove(image_path)
            
    conn.execute("DELETE FROM complaints WHERE id = ?", (id,)) # Delete the complaint record
    conn.commit()
    conn.close()
    flash("Complaint deleted successfully", "success")
    return redirect(url_for("dashboard"))

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """Route to serve uploaded images."""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.errorhandler(413)
def request_entity_too_large(error):
    """Handle file size exceeding MAX_CONTENT_LENGTH."""
    flash("File is too large. Maximum size allowed is 2MB.", "danger")
    return redirect(url_for('submit'))

@app.route("/logout")
def logout():
    session.pop("admin", None)
    return redirect(url_for("home"))

if __name__ == "__main__":
    app.run(debug=True)
