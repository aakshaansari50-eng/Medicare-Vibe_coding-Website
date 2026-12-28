from django.urls import path
from . import views

urlpatterns = [
    # Public website pages
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),
    path('doctors/', views.doctors_list, name='doctors'),
    path('doctors/<int:doctor_id>/', views.doctor_detail, name='doctor_detail'),

    # Authentication
    path('signup/', views.signup_view, name='signup'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Patient module
    path('patient/dashboard/', views.patient_dashboard, name='patient_dashboard'),
    path('patient/profile/', views.patient_profile, name='patient_profile'),
    path('patient/book-appointment/', views.book_appointment, name='book_appointment'),
    path('patient/appointments/', views.my_appointments, name='my_appointments'),
    path('patient/prescriptions/', views.my_prescriptions, name='my_prescriptions'),

    # Shared appointment actions (protected by role & ownership checks)
    path('appointments/<int:appointment_id>/', views.appointment_detail, name='appointment_detail'),
    path('appointments/<int:appointment_id>/cancel/', views.cancel_appointment, name='cancel_appointment'),
    path('appointments/<int:appointment_id>/status/', views.update_appointment_status, name='update_appointment_status'),

    # Doctor module
    path('doctor/dashboard/', views.doctor_dashboard, name='doctor_dashboard'),
    path('doctor/profile/', views.doctor_profile, name='doctor_profile'),
    path('doctor/appointments/', views.doctor_appointments, name='doctor_appointments'),
    path('doctor/availability/', views.manage_availability, name='manage_availability'),
    path('doctor/appointments/<int:appointment_id>/prescription/', views.add_prescription, name='add_prescription'),

    # Admin module
    path('admin-panel/dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-panel/patients/', views.manage_patients, name='manage_patients'),
    path('admin-panel/doctors/', views.manage_doctors, name='manage_doctors'),
    path('admin-panel/departments/', views.manage_departments, name='manage_departments'),
    path('admin-panel/appointments/', views.manage_appointments, name='manage_appointments'),

    # Simple JSON endpoints for slot loading and FAQ assistant
    path('api/doctors-by-department/', views.get_doctors_by_department, name='api_doctors_by_department'),
    path('api/available-slots/', views.get_available_slots, name='api_available_slots'),
    path('api/faq-assistant/', views.faq_assistant_api, name='api_faq_assistant'),
]
