# MediCare – Smart Healthcare Appointment & Patient Management System

MediCare is a complete, database-connected healthcare appointment booking and patient management web application built with **Python, Django, MySQL, Bootstrap 5, HTML5, CSS3, and minimal JavaScript**.

Designed as a clean, beginner-friendly Python Backend Developer portfolio project using **function-based views**, **Django ModelForms**, **Django ORM**, and **built-in Django authentication**.

---

## Features

### 1. Public Website
- Modern healthcare homepage with live database counts, specialties, featured doctors, testimonials, and quick doctor search.
- About, Doctors directory (search + department filter), Doctor Detail (with weekly schedule), and Contact page (email via `send_mail()`).

### 2. Authentication & Role-Based Access Control
- Three roles: **Patient**, **Doctor**, and **Admin**.
- Django password hashing (no plain-text passwords stored).
- Strict role & ownership checks protecting dashboards, appointments, and prescriptions.
- Doctor accounts require admin approval before login.

### 3. Patient Module
- Registration with full validation, duplicate email check, and profile photo upload.
- Dashboard with real MySQL statistics (total, upcoming, completed, cancelled).
- Profile management with profile picture updates.
- Real-time Appointment Booking (past dates blocked, booked slots hidden, unique `MC-YYYYMMDD-XXXXXX` ID generated, double-booking prevented at both view and MySQL constraint levels).
- Appointment history with status filters, detailed view, and cancellation.
- Digital Prescriptions viewer with multiple medicines, dosage, frequency, duration, and doctor's advice.

### 4. Doctor Module
- Dashboard with real statistics, today's schedule, and pending approval cards.
- Profile management (specialization, qualification, experience, fees, department, about, photo).
- Assigned appointments management (filter by status/date, search by patient/ID, Accept/Reject/Complete).
- Weekly availability management (weekday, start/end time, slot duration, pause/enable, edit/delete).
- Multi-medicine Prescription creator/editor with optional file attachment.

### 5. Admin Module
- Protected Admin Dashboard (`/admin-panel/dashboard/`) with 8 real MySQL KPI stats.
- Built-in reports: Monthly Appointments, Monthly Patient Registrations, and Doctor-wise Appointment Report.
- Full CRUD for **Patients**, **Doctors** (with approval toggle), **Departments**, and **Appointments**.

### 6. Email Notifications & Optional AI FAQ Assistant
- Development email notifications logged to the console via `send_mail()` on registration, booking, confirmation, and cancellation.
- Optional server-side **AI Healthcare FAQ Assistant** widget (reads `AI_API_KEY` from `.env`; falls back to built-in FAQ responses when no key is set; never diagnoses or prescribes).

---

## Project Structure

```text
MediCare/
├── manage.py
├── requirements.txt
├── .env.example
├── .env
├── README.md
├── myproject/
│   ├── __init__.py          # PyMySQL setup & MariaDB 10.4 / MySQL 8 compatibility
│   ├── settings.py          # MySQL-only database configuration, media, email, env vars
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
└── myapp/
    ├── migrations/
    ├── models.py            # 8 relational models + slot_lock_key unique constraint
    ├── views.py             # Function-based views with role & ownership checks
    ├── urls.py
    ├── forms.py             # Django ModelForms & validation helpers
    ├── admin.py
    ├── templates/
    │   ├── base.html
    │   ├── includes/        # Reusable navbar, footer, sidebars, alerts, FAQ widget
    │   └── *.html           # All public, patient, doctor, and admin pages
    ├── static/
    │   ├── css/style.css
    │   ├── js/script.js
    │   └── images/
    └── media/
        ├── profile/
        └── prescriptions/
```

---

## Database Setup (MySQL / MariaDB ONLY)

1. Start **MySQL** (or **XAMPP MySQL / MariaDB**).
2. Create the database:

```sql
CREATE DATABASE medicare_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

3. Copy `.env.example` to `.env` and update your credentials:

```env
DB_NAME=medicare_db
DB_USER=root
DB_PASSWORD=
DB_HOST=127.0.0.1
DB_PORT=3306
```

---

## Installation & Running the Project

```bash
cd MediCare

# 1. Install dependencies
python -m pip install -r requirements.txt

# 2. Create and apply database migrations
python manage.py makemigrations
python manage.py migrate

# 3. Create an admin superuser
python manage.py createsuperuser

# 4. Run the development server
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser.

---

## Production SMTP & Optional AI FAQ Setup

In `.env`, update these variables when deploying:

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password

# Optional (leave blank to use built-in FAQ responses)
AI_API_KEY=
AI_API_PROVIDER=gemini   # or openai
```
