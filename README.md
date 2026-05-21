# Smart Complaint Management System

A Flask-based college complaint management portal with anonymous complaints, complaint tracking, image uploads, admin dashboard, and analytics.

## Features

- Anonymous complaint submission
- Complaint tracking using Complaint ID
- Admin dashboard
- Department-wise complaint routing
- Image upload support
- Complaint status updates
- Bootstrap responsive UI
- SQLite database integration

---

## Installation

### 1. Clone Repository

```bash
git clone <your-repository-url>
cd smart-complaint-system
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run Application

```bash
python app.py
```

OR using Waitress:

```bash
waitress-serve --host=0.0.0.0 --port=5000 app:app
```

---

## Open in Browser

```text
http://127.0.0.1:5000
```

---

## Default Admin Login

Username: admin

Password: admin123

---

## Tech Stack

- Python Flask
- SQLite
- Bootstrap 5
- HTML/CSS/JavaScript

---

## Future Improvements

- Escalation system
- Advanced analytics dashboard
- Search and filters
- Password hashing
- Email notifications
- PDF export

