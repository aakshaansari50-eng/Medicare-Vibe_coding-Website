# MediCare – Smart Healthcare Appointment & Patient Management System

MediCare is a full-featured Django-based healthcare web application designed to simplify doctor appointment booking and patient management. It provides dedicated dashboards for Patients, Doctors, and Admins, along with appointment scheduling, digital prescriptions, automated email notifications, and an optional AI-powered healthcare FAQ assistant.

## Features

- **User Authentication:** Secure registration, login, logout, and role-based access for Patients, Doctors, and Admins.
- **Patient Management:** Patient registration, profile management, profile photo upload, and appointment history.
- **Doctor Management:** Doctor profiles, department management, account approval, and availability scheduling.
- **Appointment Booking:** Online appointment booking with unique appointment IDs, date validation, and double-booking prevention.
- **Appointment Management:** Appointment confirmation, cancellation, status tracking, and appointment history.
- **Digital Prescriptions:** Doctors can create prescriptions with multiple medicines, dosage, frequency, duration, and medical advice.
- **Doctor Dashboard:** Manage assigned appointments, schedules, availability, and patient prescriptions.
- **Admin Dashboard:** Manage patients, doctors, departments, appointments, and doctor account approvals.
- **Reports & Statistics:** Monthly appointment reports, patient registration reports, and doctor-wise appointment reports.
- **Email Notifications:** Automated email notifications for registration, appointment booking, confirmation, and cancellation.
- **AI Healthcare Assistant:** Optional AI-powered FAQ assistant with built-in FAQ fallback responses.

## Technologies Used

- **Backend:** Python, Django
- **Database:** MySQL
- **Frontend:** HTML5, CSS3, Bootstrap 5
- **Additional Tools:** Django ORM, Django ModelForms, Django Authentication, Python `send_mail()`
- **AI Integration:** Optional AI API integration

## Project Structure

```text
MediCare/
├── manage.py
├── requirements.txt
├── .env.example
├── .gitignore
├── medicare/              # Main project settings and configuration
├── accounts/              # User authentication and profile management
├── patients/              # Patient dashboard and appointments
├── doctors/               # Doctor dashboard and availability
├── appointments/          # Appointment booking and management
├── prescriptions/         # Digital prescription management
├── departments/           # Medical department management
├── templates/             # HTML templates
├── static/                # CSS, JavaScript, and images
└── media/                 # Uploaded profile and prescription files
```

*Note: Update the folder and app names above according to your actual project structure.*

## Screenshots

Add your actual project screenshots inside the `screenshots/` folder.

- **Home Page:** `![Home Page](screenshots/home.png)`
- **Patient Dashboard:** `![Patient Dashboard](screenshots/patient-dashboard.png)`
- **Doctor Dashboard:** `![Doctor Dashboard](screenshots/doctor-dashboard.png)`
- **Admin Dashboard:** `![Admin Dashboard](screenshots/admin-dashboard.png)`
- **Appointment Booking:** `![Appointment Booking](screenshots/appointment-booking.png)`

## Installation Guide

### 1. Clone the Repository

```bash
git clone https://github.com/your-username/medicare-healthcare-management.git
cd medicare-healthcare-management
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```bash
venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Environment Configuration

- Create a `.env` file in the project root.
- Copy the required variables from `.env.example`.
- Configure your Django secret key, MySQL database credentials, email settings, and optional AI API key.
- Add your actual credentials only to `.env`, never commit this file to GitHub.

### 5. Create the MySQL Database

Create a database in MySQL:

```sql
CREATE DATABASE medicare_db;
```

Make sure your database settings in `.env` match your MySQL configuration.

### 6. Run Database Migrations

```bash
python manage.py makemigrations
python manage.py migrate
```

### 7. Create a Superuser

```bash
python manage.py createsuperuser
```

### 8. Run the Development Server

```bash
python manage.py runserver
```

Open the application in your browser:

`http://127.0.0.1:8000/`

## Known Limitations

- The application is currently designed for local development and requires proper server configuration for production deployment.
- Email notifications require valid SMTP configuration.
- The AI healthcare FAQ assistant requires an API key for AI-based responses; built-in FAQ responses are available as a fallback.
- Uploaded media files require proper storage configuration when deployed.

## Future Roadmap

- Integrate online payment options for healthcare services.
- Add video consultation functionality.
- Implement advanced analytics and downloadable reports.
- Add appointment reminders and notifications.
- Improve deployment and cloud-based media storage.
- Extend multilingual support.

