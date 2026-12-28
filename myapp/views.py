import json
from collections import Counter
from datetime import date, datetime, time

import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    AdminDoctorForm,
    AppointmentBookingForm,
    ContactForm,
    DepartmentForm,
    DoctorAvailabilityForm,
    DoctorProfileForm,
    PatientProfileForm,
    PatientRegistrationForm,
    PrescriptionForm,
)
from .models import (
    Appointment,
    Department,
    DoctorAvailability,
    DoctorProfile,
    PatientProfile,
    Prescription,
    PrescriptionMedicine,
    UserProfile,
)


# ---------------------------------------------------------------------------
# Helper Functions (simple, readable, reusable)
# ---------------------------------------------------------------------------

def get_user_role(user):
    """Return the role string for a logged-in user: patient, doctor, or admin."""
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return 'admin'
    try:
        return user.profile.role
    except UserProfile.DoesNotExist:
        return 'patient'


def split_full_name(full_name):
    """Split a full name into (first_name, last_name)."""
    parts = full_name.strip().split()
    if not parts:
        return '', ''
    first_name = parts[0]
    last_name = ' '.join(parts[1:]) if len(parts) > 1 else ''
    return first_name, last_name


def send_medicare_email(subject, message, recipient_email):
    """Safely send an email using Django's configured email backend."""
    if not recipient_email:
        return
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=True,
        )
    except Exception:
        # Email failure should never crash core booking/registration workflows.
        pass


def get_available_slots_for_doctor_date(doctor, selected_date):
    """
    Calculate open time slots for a doctor on a specific date.
    Automatically excludes already booked (Pending/Confirmed/Completed) slots
    and past times if the selected date is today.
    """
    if selected_date < timezone.localdate():
        return []

    weekday = selected_date.weekday()
    windows = DoctorAvailability.objects.filter(
        doctor=doctor,
        weekday=weekday,
        is_active=True,
    ).order_by('start_time')

    if not windows.exists():
        return []

    # Active appointments already occupy those slots
    booked_times = set(
        Appointment.objects.filter(
            doctor=doctor,
            appointment_date=selected_date,
            status__in=Appointment.ACTIVE_STATUSES,
        ).values_list('appointment_time', flat=True)
    )

    now_local = timezone.localtime()
    is_today = selected_date == now_local.date()

    available_slots = []
    seen = set()
    for window in windows:
        for slot_time in window.get_time_slots():
            if slot_time in seen or slot_time in booked_times:
                continue
            if is_today and slot_time <= now_local.time():
                continue
            seen.add(slot_time)
            available_slots.append(slot_time)

    available_slots.sort()
    return available_slots


def redirect_to_dashboard(user):
    """Redirect a user to the dashboard that matches their role."""
    role = get_user_role(user)
    if role == 'admin':
        return redirect('admin_dashboard')
    if role == 'doctor':
        return redirect('doctor_dashboard')
    return redirect('patient_dashboard')


def get_faq_fallback_response(question):
    """Rule-based healthcare & MediCare FAQ replies used when no AI API key is set."""
    q = question.lower()
    disclaimer = (
        "\n\nDisclaimer: I provide general wellness and platform guidance only. "
        "I cannot diagnose medical conditions or prescribe medications. Please consult "
        "a qualified doctor for personal medical advice."
    )

    if any(word in q for word in ['book', 'appointment', 'schedule', 'slot']):
        answer = (
            "To book an appointment on MediCare:\n"
            "1. Log in or register as a patient.\n"
            "2. Open 'Doctors' or click 'Book Appointment'.\n"
            "3. Choose a department, doctor, and preferred date.\n"
            "4. Pick an available time slot and describe your reason for visiting.\n"
            "5. Submit to receive your unique appointment number."
        )
    elif any(word in q for word in ['cancel', 'reschedule']):
        answer = (
            "To cancel an appointment, go to 'My Appointments' in your patient dashboard, "
            "open an eligible Pending or Confirmed appointment, and click 'Cancel Appointment'. "
            "The cancelled slot is immediately freed up."
        )
    elif any(word in q for word in ['prescription', 'medicine', 'report']):
        answer = (
            "After your doctor completes your consultation and records a prescription, "
            "you can view medicines, dosage, frequency, duration, and advice under "
            "'My Prescriptions' in your patient dashboard."
        )
    elif any(word in q for word in ['register', 'signup', 'sign up', 'account']):
        answer = (
            "Click 'Register' in the navigation bar to create a free patient account with "
            "your name, email, mobile number, date of birth, gender, address, and password. "
            "Doctor accounts are created and approved by the MediCare admin."
        )
    elif any(word in q for word in ['doctor', 'department', 'special']):
        answer = (
            "Visit the 'Doctors' page to browse approved doctors by department, experience, "
            "qualification, consultation fee, and weekly availability."
        )
    elif any(word in q for word in ['emergency', 'urgent', 'chest pain', 'breathing']):
        answer = (
            "If you are experiencing a medical emergency such as severe chest pain, trouble "
            "breathing, heavy bleeding, or sudden weakness, please call your local emergency "
            "number or visit the nearest hospital emergency department immediately."
        )
    elif any(word in q for word in ['sleep', 'water', 'hydration', 'exercise', 'wellness', 'diet', 'healthy']):
        answer = (
            "General wellness tips include drinking enough water daily, aiming for 7–9 hours "
            "of sleep, eating balanced meals with fruits and vegetables, staying physically active "
            "for at least 30 minutes most days, and scheduling regular check-ups with a physician."
        )
    elif any(word in q for word in ['contact', 'support', 'help', 'hour']):
        answer = (
            "You can reach the MediCare support team through our 'Contact' page, "
            "call +91 98765 43210, or email support@medicare.local. Our support desk is "
            "available Monday to Saturday, 8:00 AM – 8:00 PM."
        )
    else:
        answer = (
            "Hi! I am the MediCare Assistant. I can help you with booking or cancelling "
            "appointments, finding doctors and departments, checking prescriptions, "
            "account registration, and general wellness tips. Try asking: "
            "'How do I book an appointment?' or 'Where can I see my prescriptions?'"
        )
    return answer + disclaimer


# ---------------------------------------------------------------------------
# Public Website Views
# ---------------------------------------------------------------------------

def home(request):
    """Public homepage with live MediCare database highlights."""
    departments = Department.objects.filter(is_active=True)[:6]
    featured_doctors = DoctorProfile.objects.filter(
        is_approved=True
    ).select_related('user', 'user__profile', 'department')[:4]

    stats = {
        'total_doctors': DoctorProfile.objects.filter(is_approved=True).count(),
        'total_departments': Department.objects.filter(is_active=True).count(),
        'total_patients': PatientProfile.objects.count(),
        'completed_appointments': Appointment.objects.filter(status='Completed').count(),
    }

    context = {
        'departments': departments,
        'featured_doctors': featured_doctors,
        'stats': stats,
    }
    return render(request, 'index.html', context)


def about(request):
    """About MediCare page with live organization counts."""
    context = {
        'total_doctors': DoctorProfile.objects.filter(is_approved=True).count(),
        'total_departments': Department.objects.filter(is_active=True).count(),
        'total_patients': PatientProfile.objects.count(),
        'total_appointments': Appointment.objects.count(),
    }
    return render(request, 'about.html', context)


def contact(request):
    """Public Contact page that emails the support inbox."""
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            name = form.cleaned_data['name']
            email = form.cleaned_data['email']
            subject = form.cleaned_data['subject']
            message_body = form.cleaned_data['message']

            send_medicare_email(
                subject=f"[MediCare Contact] {subject}",
                message=f"From: {name} <{email}>\n\n{message_body}",
                recipient_email='support@medicare.local',
            )
            messages.success(request, 'Thank you for contacting MediCare! Our team will respond shortly.')
            return redirect('contact')
        else:
            messages.error(request, 'Please correct the errors in the contact form.')
    else:
        form = ContactForm()

    return render(request, 'contact.html', {'form': form})


def doctors_list(request):
    """Public searchable and filterable list of approved doctors."""
    doctors = DoctorProfile.objects.filter(is_approved=True).select_related(
        'user', 'user__profile', 'department'
    )
    departments = Department.objects.filter(is_active=True)

    search_query = request.GET.get('q', '').strip()
    department_id = request.GET.get('department', '').strip()

    if search_query:
        clean_query = search_query.replace('Dr.', '').replace('dr.', '').strip()
        terms = clean_query.split() if clean_query else [search_query]
        for term in terms:
            doctors = doctors.filter(
                Q(user__first_name__icontains=term)
                | Q(user__last_name__icontains=term)
                | Q(specialization__icontains=term)
                | Q(qualification__icontains=term)
                | Q(department__name__icontains=term)
            )

    if department_id and department_id.isdigit():
        doctors = doctors.filter(department_id=int(department_id))

    context = {
        'doctors': doctors,
        'departments': departments,
        'search_query': search_query,
        'selected_department': department_id,
    }
    return render(request, 'doctors.html', context)


def doctor_detail(request, doctor_id):
    """Detailed public profile of a single approved doctor."""
    doctor = get_object_or_404(
        DoctorProfile.objects.select_related('user', 'user__profile', 'department'),
        pk=doctor_id,
        is_approved=True,
    )
    availabilities = DoctorAvailability.objects.filter(
        doctor=doctor,
        is_active=True,
    ).order_by('weekday', 'start_time')

    context = {
        'doctor': doctor,
        'availabilities': availabilities,
    }
    return render(request, 'doctor_detail.html', context)


# ---------------------------------------------------------------------------
# Authentication Views
# ---------------------------------------------------------------------------

def signup_view(request):
    """Patient registration view."""
    if request.user.is_authenticated:
        return redirect_to_dashboard(request.user)

    if request.method == 'POST':
        form = PatientRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            full_name = form.cleaned_data['full_name']
            first_name, last_name = split_full_name(full_name)
            email = form.cleaned_data['email']
            mobile = form.cleaned_data['mobile']
            password = form.cleaned_data['password']
            profile_picture = request.FILES.get('profile_picture')

            try:
                with transaction.atomic():
                    user = User.objects.create_user(
                        username=email,
                        email=email,
                        password=password,
                        first_name=first_name,
                        last_name=last_name,
                    )
                    UserProfile.objects.create(
                        user=user,
                        role='patient',
                        mobile=mobile,
                        profile_picture=profile_picture,
                    )
                    PatientProfile.objects.create(
                        user=user,
                        date_of_birth=form.cleaned_data['date_of_birth'],
                        gender=form.cleaned_data['gender'],
                        address=form.cleaned_data['address'],
                    )

                send_medicare_email(
                    subject='Welcome to MediCare!',
                    message=(
                        f"Hello {first_name},\n\n"
                        "Your patient account on MediCare has been created successfully.\n"
                        "You can now log in, browse our specialist doctors, and book appointments.\n\n"
                        "Stay healthy,\nMediCare Team"
                    ),
                    recipient_email=email,
                )
                messages.success(request, 'Registration successful! Please log in to continue.')
                return redirect('login')
            except IntegrityError:
                messages.error(request, 'An account with this email already exists.')
        else:
            messages.error(request, 'Please fix the highlighted errors below.')
    else:
        form = PatientRegistrationForm()

    return render(request, 'signup.html', {'form': form})


def login_view(request):
    """Unified login view supporting email or username for all three roles."""
    if request.user.is_authenticated:
        return redirect_to_dashboard(request.user)

    if request.method == 'POST':
        identifier = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        if not identifier or not password:
            messages.error(request, 'Please enter both email/username and password.')
            return render(request, 'login.html')

        # Allow login with email address or username
        username_to_auth = identifier
        if '@' in identifier:
            try:
                matched_user = User.objects.get(email__iexact=identifier)
                username_to_auth = matched_user.username
            except User.DoesNotExist:
                pass

        user = authenticate(request, username=username_to_auth, password=password)
        if user is not None:
            role = get_user_role(user)
            if role == 'doctor':
                try:
                    if not user.doctor_profile.is_approved:
                        messages.warning(
                            request,
                            'Your doctor account is pending admin approval. Please contact MediCare support.',
                        )
                        return render(request, 'login.html')
                except DoctorProfile.DoesNotExist:
                    messages.error(request, 'Doctor profile not found. Please contact the administrator.')
                    return render(request, 'login.html')

            login(request, user)
            display_name = user.get_full_name() or user.username
            messages.success(request, f'Welcome back, {display_name}!')

            next_url = request.GET.get('next')
            if next_url and next_url.startswith('/'):
                return redirect(next_url)
            return redirect_to_dashboard(user)
        else:
            messages.error(request, 'Invalid email/username or password.')

    return render(request, 'login.html')


def logout_view(request):
    """Log the current user out and redirect to homepage."""
    logout(request)
    messages.info(request, 'You have been logged out successfully.')
    return redirect('home')


# ---------------------------------------------------------------------------
# Patient Module Views
# ---------------------------------------------------------------------------

@login_required
def patient_dashboard(request):
    """Patient dashboard showing real appointment statistics and quick actions."""
    if get_user_role(request.user) != 'patient':
        messages.error(request, 'Access denied. This page is for patients only.')
        return redirect_to_dashboard(request.user)

    patient, _ = PatientProfile.objects.get_or_create(user=request.user)
    appointments = Appointment.objects.filter(patient=patient).select_related(
        'doctor', 'doctor__user', 'department'
    )
    today = timezone.localdate()

    stats = {
        'total': appointments.count(),
        'upcoming': appointments.filter(
            appointment_date__gte=today,
            status__in=['Pending', 'Confirmed'],
        ).count(),
        'completed': appointments.filter(status='Completed').count(),
        'cancelled': appointments.filter(status__in=['Cancelled', 'Rejected']).count(),
    }

    upcoming_appointments = appointments.filter(
        appointment_date__gte=today,
        status__in=['Pending', 'Confirmed'],
    ).order_by('appointment_date', 'appointment_time')[:5]

    recent_prescriptions = Prescription.objects.filter(patient=patient).select_related(
        'doctor', 'doctor__user', 'appointment'
    )[:3]

    context = {
        'patient': patient,
        'stats': stats,
        'upcoming_appointments': upcoming_appointments,
        'recent_prescriptions': recent_prescriptions,
    }
    return render(request, 'patient_dashboard.html', context)


@login_required
def patient_profile(request):
    """View and update the logged-in patient's profile."""
    if get_user_role(request.user) != 'patient':
        messages.error(request, 'Access denied. This page is for patients only.')
        return redirect_to_dashboard(request.user)

    patient, _ = PatientProfile.objects.get_or_create(user=request.user)
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user, defaults={'role': 'patient'})

    if request.method == 'POST':
        form = PatientProfileForm(
            request.POST,
            request.FILES,
            instance=patient,
            user_instance=request.user,
        )
        if form.is_valid():
            with transaction.atomic():
                patient = form.save()
                first_name, last_name = split_full_name(form.cleaned_data['full_name'])
                request.user.first_name = first_name
                request.user.last_name = last_name
                request.user.email = form.cleaned_data['email']
                request.user.save()

                user_profile.mobile = form.cleaned_data['mobile']
                uploaded_picture = request.FILES.get('profile_picture')
                if uploaded_picture:
                    user_profile.profile_picture = uploaded_picture
                user_profile.save()

            messages.success(request, 'Your profile has been updated successfully.')
            return redirect('patient_profile')
        else:
            messages.error(request, 'Please correct the errors in your profile form.')
    else:
        form = PatientProfileForm(instance=patient, user_instance=request.user)

    return render(request, 'patient_profile.html', {'form': form, 'patient': patient, 'user_profile': user_profile})


@login_required
def book_appointment(request):
    """Book a new appointment with full slot availability and double-booking protection."""
    if get_user_role(request.user) != 'patient':
        messages.error(request, 'Only registered patients can book appointments.')
        return redirect_to_dashboard(request.user)

    patient, _ = PatientProfile.objects.get_or_create(user=request.user)
    departments = Department.objects.filter(is_active=True)
    doctors = DoctorProfile.objects.filter(is_approved=True).select_related('user', 'department')

    selected_department_id = request.GET.get('department', '')
    selected_doctor_id = request.GET.get('doctor', '')
    initial_data = {}

    if selected_doctor_id and selected_doctor_id.isdigit():
        try:
            doc = DoctorProfile.objects.get(pk=int(selected_doctor_id), is_approved=True)
            initial_data['doctor'] = doc
            if doc.department:
                initial_data['department'] = doc.department
                selected_department_id = str(doc.department.id)
        except DoctorProfile.DoesNotExist:
            pass
    elif selected_department_id and selected_department_id.isdigit():
        initial_data['department'] = int(selected_department_id)

    if request.method == 'POST':
        form = AppointmentBookingForm(request.POST)
        if form.is_valid():
            doctor = form.cleaned_data['doctor']
            department = form.cleaned_data['department'] or doctor.department
            appointment_date = form.cleaned_data['appointment_date']
            appointment_time = form.cleaned_data['appointment_time']
            reason = form.cleaned_data['reason'].strip()

            # Ensure the doctor is approved
            if not doctor.is_approved:
                messages.error(request, 'Selected doctor is not currently available for booking.')
                return render(request, 'book_appointment.html', {'form': form, 'departments': departments, 'doctors': doctors})

            # Ensure slot is actually in the doctor's available schedule
            valid_slots = get_available_slots_for_doctor_date(doctor, appointment_date)
            if appointment_time not in valid_slots:
                messages.error(
                    request,
                    'The selected time slot is not available. Please choose another open slot.',
                )
                return render(
                    request,
                    'book_appointment.html',
                    {
                        'form': form,
                        'departments': departments,
                        'doctors': doctors,
                        'selected_doctor_id': str(doctor.id),
                        'selected_department_id': str(department.id) if department else '',
                    },
                )

            # Prevent the same patient from booking two overlapping appointments
            patient_conflict = Appointment.objects.filter(
                patient=patient,
                appointment_date=appointment_date,
                appointment_time=appointment_time,
                status__in=Appointment.ACTIVE_STATUSES,
            ).exists()
            if patient_conflict:
                messages.error(
                    request,
                    'You already have an appointment booked at this date and time.',
                )
                return render(request, 'book_appointment.html', {'form': form, 'departments': departments, 'doctors': doctors})

            try:
                with transaction.atomic():
                    # Re-check slot inside atomic transaction
                    if Appointment.objects.filter(
                        doctor=doctor,
                        appointment_date=appointment_date,
                        appointment_time=appointment_time,
                        status__in=Appointment.ACTIVE_STATUSES,
                    ).exists():
                        messages.error(
                            request,
                            'Sorry, this slot was just booked by another patient. Please pick a different time.',
                        )
                        return render(request, 'book_appointment.html', {'form': form, 'departments': departments, 'doctors': doctors})

                    appointment = Appointment.objects.create(
                        patient=patient,
                        doctor=doctor,
                        department=department,
                        appointment_date=appointment_date,
                        appointment_time=appointment_time,
                        reason=reason,
                        status='Pending',
                    )

                send_medicare_email(
                    subject=f"MediCare Appointment Booked - {appointment.appointment_number}",
                    message=(
                        f"Hello {patient},\n\n"
                        f"Your appointment request has been submitted.\n"
                        f"Appointment ID: {appointment.appointment_number}\n"
                        f"Doctor: {doctor.full_name}\n"
                        f"Department: {department.name if department else 'General'}\n"
                        f"Date: {appointment_date.strftime('%d %b %Y')}\n"
                        f"Time: {appointment_time.strftime('%I:%M %p')}\n"
                        f"Status: Pending confirmation\n\n"
                        "Thank you for choosing MediCare."
                    ),
                    recipient_email=request.user.email,
                )

                messages.success(
                    request,
                    f'Appointment booked successfully! Your Appointment ID is {appointment.appointment_number}.',
                )
                return redirect('appointment_detail', appointment_id=appointment.id)
            except IntegrityError:
                messages.error(
                    request,
                    'This time slot has already been booked. Please select another available slot.',
                )
        else:
            messages.error(request, 'Please fill in all required fields and choose an available time slot.')
    else:
        form = AppointmentBookingForm(initial=initial_data)

    context = {
        'form': form,
        'departments': departments,
        'doctors': doctors,
        'selected_department_id': selected_department_id,
        'selected_doctor_id': selected_doctor_id,
        'today_str': timezone.localdate().isoformat(),
    }
    return render(request, 'book_appointment.html', context)


@login_required
def my_appointments(request):
    """List of the logged-in patient's appointments."""
    if get_user_role(request.user) != 'patient':
        messages.error(request, 'Access denied. This page is for patients only.')
        return redirect_to_dashboard(request.user)

    patient, _ = PatientProfile.objects.get_or_create(user=request.user)
    appointments = Appointment.objects.filter(patient=patient).select_related(
        'doctor', 'doctor__user', 'department'
    )

    status_filter = request.GET.get('status', '').strip()
    if status_filter in dict(Appointment.STATUS_CHOICES):
        appointments = appointments.filter(status=status_filter)

    context = {
        'appointments': appointments,
        'status_filter': status_filter,
        'status_choices': Appointment.STATUS_CHOICES,
    }
    return render(request, 'my_appointments.html', context)


@login_required
def appointment_detail(request, appointment_id):
    """View details for a specific appointment (strictly role & owner authorized)."""
    appointment = get_object_or_404(
        Appointment.objects.select_related(
            'patient', 'patient__user', 'patient__user__profile',
            'doctor', 'doctor__user', 'doctor__user__profile',
            'department',
        ),
        pk=appointment_id,
    )

    role = get_user_role(request.user)
    is_owner_patient = (role == 'patient' and appointment.patient.user == request.user)
    is_assigned_doctor = (role == 'doctor' and appointment.doctor.user == request.user)
    is_admin_user = (role == 'admin')

    if not (is_owner_patient or is_assigned_doctor or is_admin_user):
        messages.error(request, 'You are not authorized to view this appointment.')
        return redirect_to_dashboard(request.user)

    prescription = None
    medicines = []
    try:
        prescription = appointment.prescription
        medicines = prescription.medicines.all()
    except Prescription.DoesNotExist:
        pass

    context = {
        'appointment': appointment,
        'prescription': prescription,
        'medicines': medicines,
        'role': role,
    }
    return render(request, 'appointment_detail.html', context)


@login_required
@require_POST
def cancel_appointment(request, appointment_id):
    """Cancel an eligible appointment (patient owner or admin)."""
    appointment = get_object_or_404(Appointment, pk=appointment_id)
    role = get_user_role(request.user)

    if role == 'patient' and appointment.patient.user != request.user:
        messages.error(request, 'You cannot cancel another patient\'s appointment.')
        return redirect('my_appointments')
    elif role not in ['patient', 'admin']:
        messages.error(request, 'You are not authorized to cancel this appointment.')
        return redirect_to_dashboard(request.user)

    if not appointment.can_cancel and role != 'admin':
        messages.error(request, 'This appointment can no longer be cancelled.')
        return redirect('appointment_detail', appointment_id=appointment.id)

    if appointment.status == 'Completed':
        messages.error(request, 'Completed appointments cannot be cancelled.')
        return redirect('appointment_detail', appointment_id=appointment.id)

    appointment.status = 'Cancelled'
    appointment.save()

    send_medicare_email(
        subject=f"MediCare Appointment Cancelled - {appointment.appointment_number}",
        message=(
            f"Hello {appointment.patient},\n\n"
            f"Your appointment ({appointment.appointment_number}) with {appointment.doctor.full_name} "
            f"on {appointment.appointment_date.strftime('%d %b %Y')} at "
            f"{appointment.appointment_time.strftime('%I:%M %p')} has been cancelled.\n\n"
            "MediCare Team"
        ),
        recipient_email=appointment.patient.user.email,
    )

    messages.success(request, f'Appointment {appointment.appointment_number} has been cancelled.')
    if role == 'admin':
        return redirect('manage_appointments')
    return redirect('my_appointments')


@login_required
def my_prescriptions(request):
    """View all prescriptions belonging to the logged-in patient."""
    if get_user_role(request.user) != 'patient':
        messages.error(request, 'Access denied. This page is for patients only.')
        return redirect_to_dashboard(request.user)

    patient, _ = PatientProfile.objects.get_or_create(user=request.user)
    prescriptions = Prescription.objects.filter(patient=patient).select_related(
        'doctor', 'doctor__user', 'doctor__department', 'appointment'
    ).prefetch_related('medicines')

    return render(request, 'my_prescriptions.html', {'prescriptions': prescriptions})


# ---------------------------------------------------------------------------
# Doctor Module Views
# ---------------------------------------------------------------------------

@login_required
def doctor_dashboard(request):
    """Doctor dashboard with real database statistics and today's schedule."""
    if get_user_role(request.user) != 'doctor':
        messages.error(request, 'Access denied. This page is for doctors only.')
        return redirect_to_dashboard(request.user)

    doctor = get_object_or_404(DoctorProfile, user=request.user)
    appointments = Appointment.objects.filter(doctor=doctor).select_related(
        'patient', 'patient__user', 'department'
    )
    today = timezone.localdate()

    stats = {
        'total': appointments.count(),
        'pending': appointments.filter(status='Pending').count(),
        'confirmed': appointments.filter(status='Confirmed').count(),
        'completed': appointments.filter(status='Completed').count(),
        'today': appointments.filter(appointment_date=today).exclude(status__in=['Cancelled', 'Rejected']).count(),
        'prescriptions': Prescription.objects.filter(doctor=doctor).count(),
    }

    today_appointments = appointments.filter(
        appointment_date=today
    ).order_by('appointment_time')

    pending_appointments = appointments.filter(
        status='Pending'
    ).order_by('appointment_date', 'appointment_time')[:5]

    context = {
        'doctor': doctor,
        'stats': stats,
        'today_appointments': today_appointments,
        'pending_appointments': pending_appointments,
    }
    return render(request, 'doctor_dashboard.html', context)


@login_required
def doctor_profile(request):
    """View and update the logged-in doctor's profile."""
    if get_user_role(request.user) != 'doctor':
        messages.error(request, 'Access denied. This page is for doctors only.')
        return redirect_to_dashboard(request.user)

    doctor = get_object_or_404(DoctorProfile, user=request.user)
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user, defaults={'role': 'doctor'})

    if request.method == 'POST':
        form = DoctorProfileForm(
            request.POST,
            request.FILES,
            instance=doctor,
            user_instance=request.user,
        )
        if form.is_valid():
            with transaction.atomic():
                doctor = form.save()
                first_name, last_name = split_full_name(form.cleaned_data['full_name'])
                request.user.first_name = first_name
                request.user.last_name = last_name
                request.user.email = form.cleaned_data['email']
                request.user.save()

                user_profile.mobile = form.cleaned_data['mobile']
                uploaded_picture = request.FILES.get('profile_picture')
                if uploaded_picture:
                    user_profile.profile_picture = uploaded_picture
                user_profile.save()

            messages.success(request, 'Doctor profile updated successfully.')
            return redirect('doctor_profile')
        else:
            messages.error(request, 'Please correct the errors in the form.')
    else:
        form = DoctorProfileForm(instance=doctor, user_instance=request.user)

    return render(request, 'doctor_profile.html', {'form': form, 'doctor': doctor, 'user_profile': user_profile})


@login_required
def doctor_appointments(request):
    """List and filter appointments assigned strictly to the logged-in doctor."""
    if get_user_role(request.user) != 'doctor':
        messages.error(request, 'Access denied. This page is for doctors only.')
        return redirect_to_dashboard(request.user)

    doctor = get_object_or_404(DoctorProfile, user=request.user)
    appointments = Appointment.objects.filter(doctor=doctor).select_related(
        'patient', 'patient__user', 'department'
    )

    status_filter = request.GET.get('status', '').strip()
    date_filter = request.GET.get('date', '').strip()
    search_query = request.GET.get('q', '').strip()

    if status_filter in dict(Appointment.STATUS_CHOICES):
        appointments = appointments.filter(status=status_filter)

    if date_filter:
        appointments = appointments.filter(appointment_date=date_filter)

    if search_query:
        for term in search_query.split():
            appointments = appointments.filter(
                Q(appointment_number__icontains=term)
                | Q(patient__user__first_name__icontains=term)
                | Q(patient__user__last_name__icontains=term)
                | Q(patient__user__email__icontains=term)
                | Q(patient__user__profile__mobile__icontains=term)
            )

    context = {
        'doctor': doctor,
        'appointments': appointments,
        'status_filter': status_filter,
        'date_filter': date_filter,
        'search_query': search_query,
        'status_choices': Appointment.STATUS_CHOICES,
    }
    return render(request, 'doctor_appointments.html', context)


@login_required
@require_POST
def update_appointment_status(request, appointment_id):
    """Allow an assigned doctor or admin to update an appointment's status."""
    appointment = get_object_or_404(Appointment, pk=appointment_id)
    role = get_user_role(request.user)

    if role == 'doctor' and appointment.doctor.user != request.user:
        messages.error(request, 'You can only manage your own appointments.')
        return redirect('doctor_appointments')
    if role not in ['doctor', 'admin']:
        messages.error(request, 'You are not authorized to perform this action.')
        return redirect_to_dashboard(request.user)

    new_status = request.POST.get('status', '').strip()
    doctor_notes = request.POST.get('doctor_notes', '').strip()

    if new_status not in dict(Appointment.STATUS_CHOICES):
        messages.error(request, 'Invalid appointment status.')
        return redirect('appointment_detail', appointment_id=appointment.id)

    try:
        appointment.status = new_status
        if doctor_notes:
            appointment.doctor_notes = doctor_notes
        appointment.save()

        if new_status == 'Confirmed':
            send_medicare_email(
                subject=f"MediCare Appointment Confirmed - {appointment.appointment_number}",
                message=(
                    f"Hello {appointment.patient},\n\n"
                    f"Great news! Your appointment ({appointment.appointment_number}) with "
                    f"{appointment.doctor.full_name} on {appointment.appointment_date.strftime('%d %b %Y')} "
                    f"at {appointment.appointment_time.strftime('%I:%M %p')} has been CONFIRMED.\n\n"
                    "Please arrive 10 minutes before your scheduled time.\nMediCare Team"
                ),
                recipient_email=appointment.patient.user.email,
            )
        elif new_status in ['Rejected', 'Cancelled']:
            send_medicare_email(
                subject=f"MediCare Appointment {new_status} - {appointment.appointment_number}",
                message=(
                    f"Hello {appointment.patient},\n\n"
                    f"Your appointment ({appointment.appointment_number}) with "
                    f"{appointment.doctor.full_name} on {appointment.appointment_date.strftime('%d %b %Y')} "
                    f"at {appointment.appointment_time.strftime('%I:%M %p')} has been {new_status.lower()}.\n"
                    "You may book another available slot at any time.\n\nMediCare Team"
                ),
                recipient_email=appointment.patient.user.email,
            )

        messages.success(request, f'Appointment {appointment.appointment_number} updated to {new_status}.')
    except IntegrityError:
        messages.error(
            request,
            'Cannot reactivate this slot because another active appointment already exists for that time.',
        )

    next_url = request.POST.get('next', '')
    if next_url and next_url.startswith('/'):
        return redirect(next_url)
    if role == 'admin':
        return redirect('manage_appointments')
    return redirect('doctor_appointments')


@login_required
def manage_availability(request):
    """Doctors can add, edit, toggle, and delete weekly availability windows."""
    if get_user_role(request.user) != 'doctor':
        messages.error(request, 'Access denied. This page is for doctors only.')
        return redirect_to_dashboard(request.user)

    doctor = get_object_or_404(DoctorProfile, user=request.user)
    availabilities = DoctorAvailability.objects.filter(doctor=doctor).order_by('weekday', 'start_time')

    edit_id = request.GET.get('edit', '')
    edit_instance = None
    if edit_id and edit_id.isdigit():
        edit_instance = get_object_or_404(DoctorAvailability, pk=int(edit_id), doctor=doctor)

    if request.method == 'POST':
        action = request.POST.get('action', 'save')
        slot_id = request.POST.get('slot_id', '')

        if action == 'delete' and slot_id.isdigit():
            slot = get_object_or_404(DoctorAvailability, pk=int(slot_id), doctor=doctor)
            slot.delete()
            messages.success(request, 'Availability slot removed.')
            return redirect('manage_availability')

        if action == 'toggle' and slot_id.isdigit():
            slot = get_object_or_404(DoctorAvailability, pk=int(slot_id), doctor=doctor)
            slot.is_active = not slot.is_active
            slot.save()
            state = 'activated' if slot.is_active else 'paused'
            messages.success(request, f'Availability slot {state}.')
            return redirect('manage_availability')

        instance = None
        if slot_id and slot_id.isdigit():
            instance = get_object_or_404(DoctorAvailability, pk=int(slot_id), doctor=doctor)

        form = DoctorAvailabilityForm(request.POST, instance=instance)
        if form.is_valid():
            availability = form.save(commit=False)
            availability.doctor = doctor
            try:
                availability.full_clean()
                availability.save()
                msg = 'Availability updated successfully.' if instance else 'New availability added successfully.'
                messages.success(request, msg)
                return redirect('manage_availability')
            except IntegrityError:
                messages.error(request, 'This exact availability window already exists.')
            except Exception as exc:
                messages.error(request, str(exc))
        else:
            messages.error(request, 'Please check the weekday, start time, end time, and slot duration.')
    else:
        form = DoctorAvailabilityForm(instance=edit_instance)

    context = {
        'doctor': doctor,
        'availabilities': availabilities,
        'form': form,
        'edit_instance': edit_instance,
    }
    return render(request, 'manage_availability.html', context)


@login_required
def add_prescription(request, appointment_id):
    """Doctors add or edit a prescription with multiple medicines for an appointment."""
    if get_user_role(request.user) != 'doctor':
        messages.error(request, 'Only authorized doctors can create prescriptions.')
        return redirect_to_dashboard(request.user)

    doctor = get_object_or_404(DoctorProfile, user=request.user)
    appointment = get_object_or_404(
        Appointment.objects.select_related('patient', 'patient__user', 'department'),
        pk=appointment_id,
    )

    # Strict ownership check
    if appointment.doctor != doctor:
        messages.error(request, 'You can only add prescriptions for your own appointments.')
        return redirect('doctor_appointments')

    existing_prescription = None
    existing_medicines = []
    try:
        existing_prescription = appointment.prescription
        existing_medicines = list(existing_prescription.medicines.all())
    except Prescription.DoesNotExist:
        pass

    if request.method == 'POST':
        form = PrescriptionForm(request.POST, request.FILES, instance=existing_prescription)
        med_names = request.POST.getlist('medicine_name[]')
        dosages = request.POST.getlist('dosage[]')
        frequencies = request.POST.getlist('frequency[]')
        durations = request.POST.getlist('duration[]')
        med_notes = request.POST.getlist('medicine_notes[]')

        # Gather non-empty medicine entries
        medicines_to_save = []
        for idx, name in enumerate(med_names):
            clean_name = name.strip()
            if not clean_name:
                continue
            medicines_to_save.append({
                'medicine_name': clean_name,
                'dosage': dosages[idx].strip() if idx < len(dosages) else '',
                'frequency': frequencies[idx].strip() if idx < len(frequencies) else '',
                'duration': durations[idx].strip() if idx < len(durations) else '',
                'notes': med_notes[idx].strip() if idx < len(med_notes) else '',
            })

        if form.is_valid():
            if not medicines_to_save:
                messages.error(request, 'Please add at least one medicine to the prescription.')
            else:
                with transaction.atomic():
                    prescription = form.save(commit=False)
                    prescription.appointment = appointment
                    prescription.patient = appointment.patient
                    prescription.doctor = doctor
                    if request.FILES.get('attachment'):
                        prescription.attachment = request.FILES.get('attachment')
                    prescription.save()

                    # Replace existing medicines with the submitted list
                    prescription.medicines.all().delete()
                    for med in medicines_to_save:
                        PrescriptionMedicine.objects.create(
                            prescription=prescription,
                            medicine_name=med['medicine_name'],
                            dosage=med['dosage'] or 'As directed',
                            frequency=med['frequency'] or 'As directed',
                            duration=med['duration'] or 'As directed',
                            notes=med['notes'],
                        )

                    if request.POST.get('mark_completed') == 'on' and appointment.status != 'Completed':
                        appointment.status = 'Completed'
                        appointment.save()

                messages.success(
                    request,
                    f'Prescription saved for {appointment.patient} ({appointment.appointment_number}).',
                )
                return redirect('appointment_detail', appointment_id=appointment.id)
        else:
            messages.error(request, 'Please check the prescription details and try again.')
    else:
        form = PrescriptionForm(instance=existing_prescription)

    context = {
        'doctor': doctor,
        'appointment': appointment,
        'form': form,
        'existing_prescription': existing_prescription,
        'existing_medicines': existing_medicines,
    }
    return render(request, 'add_prescription.html', context)


# ---------------------------------------------------------------------------
# Admin Dashboard & Management Views
# ---------------------------------------------------------------------------

@login_required
def admin_dashboard(request):
    """Protected admin dashboard displaying real MySQL statistics and reports."""
    if get_user_role(request.user) != 'admin':
        messages.error(request, 'Access denied. Administrators only.')
        return redirect_to_dashboard(request.user)

    stats = {
        'total_patients': PatientProfile.objects.count(),
        'total_doctors': DoctorProfile.objects.count(),
        'approved_doctors': DoctorProfile.objects.filter(is_approved=True).count(),
        'pending_doctors': DoctorProfile.objects.filter(is_approved=False).count(),
        'total_departments': Department.objects.count(),
        'total_appointments': Appointment.objects.count(),
        'pending_appointments': Appointment.objects.filter(status='Pending').count(),
        'confirmed_appointments': Appointment.objects.filter(status='Confirmed').count(),
        'completed_appointments': Appointment.objects.filter(status='Completed').count(),
        'cancelled_appointments': Appointment.objects.filter(status__in=['Cancelled', 'Rejected']).count(),
    }

    recent_appointments = Appointment.objects.select_related(
        'patient', 'patient__user', 'doctor', 'doctor__user', 'department'
    )[:8]

    # Reports from real MySQL data (Python grouping works on Windows MySQL/MariaDB
    # even when MySQL timezone tables are not pre-loaded).
    appt_month_counts = Counter()
    for appt_date in Appointment.objects.values_list('appointment_date', flat=True):
        if appt_date:
            month_start = date(appt_date.year, appt_date.month, 1)
            appt_month_counts[month_start] += 1
    monthly_appointments = [
        {'month': month, 'total': total}
        for month, total in sorted(appt_month_counts.items(), reverse=True)[:6]
    ]

    doctor_reports = (
        DoctorProfile.objects.select_related('user', 'department')
        .annotate(
            total_appts=Count('appointments'),
            completed_appts=Count('appointments', filter=Q(appointments__status='Completed')),
            pending_appts=Count('appointments', filter=Q(appointments__status='Pending')),
        )
        .order_by('-total_appts')[:10]
    )

    patient_month_counts = Counter()
    for created_dt in PatientProfile.objects.values_list('created_at', flat=True):
        if created_dt:
            local_dt = timezone.localtime(created_dt)
            month_start = date(local_dt.year, local_dt.month, 1)
            patient_month_counts[month_start] += 1
    monthly_patients = [
        {'month': month, 'total': total}
        for month, total in sorted(patient_month_counts.items(), reverse=True)[:6]
    ]

    context = {
        'stats': stats,
        'recent_appointments': recent_appointments,
        'monthly_appointments': monthly_appointments,
        'doctor_reports': doctor_reports,
        'monthly_patients': monthly_patients,
    }
    return render(request, 'admin_dashboard.html', context)


@login_required
def manage_patients(request):
    """Admin CRUD for adding, viewing, searching, updating, and deleting patients."""
    if get_user_role(request.user) != 'admin':
        messages.error(request, 'Access denied. Administrators only.')
        return redirect_to_dashboard(request.user)

    if request.method == 'POST':
        action = request.POST.get('action', '')
        patient_id = request.POST.get('patient_id', '')

        if action == 'create':
            full_name = request.POST.get('full_name', '').strip()
            email = request.POST.get('email', '').strip().lower()
            mobile = request.POST.get('mobile', '').strip()
            password = request.POST.get('password', '')
            gender = request.POST.get('gender', 'Male')
            blood_group = request.POST.get('blood_group', '').strip()
            address = request.POST.get('address', '').strip()
            emergency_contact = request.POST.get('emergency_contact', '').strip()
            dob_str = request.POST.get('date_of_birth', '').strip()
            profile_picture = request.FILES.get('profile_picture')

            if not full_name or not email or not password:
                messages.error(request, 'Full name, email, and password are required to add a patient.')
                return redirect('manage_patients')

            if len(password) < 8:
                messages.error(request, 'Password must be at least 8 characters long.')
                return redirect('manage_patients')

            if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
                messages.error(request, 'An account with this email already exists.')
                return redirect('manage_patients')

            dob = None
            if dob_str:
                try:
                    dob = datetime.strptime(dob_str, '%Y-%m-%d').date()
                    if dob > timezone.localdate():
                        messages.error(request, 'Date of birth cannot be in the future.')
                        return redirect('manage_patients')
                except ValueError:
                    messages.error(request, 'Invalid date of birth format.')
                    return redirect('manage_patients')

            try:
                with transaction.atomic():
                    first_name, last_name = split_full_name(full_name)
                    user = User.objects.create_user(
                        username=email,
                        email=email,
                        password=password,
                        first_name=first_name,
                        last_name=last_name,
                    )
                    UserProfile.objects.create(
                        user=user,
                        role='patient',
                        mobile=mobile,
                        profile_picture=profile_picture,
                    )
                    PatientProfile.objects.create(
                        user=user,
                        date_of_birth=dob,
                        gender=gender,
                        blood_group=blood_group,
                        address=address,
                        emergency_contact=emergency_contact,
                    )
                send_medicare_email(
                    subject='Welcome to MediCare!',
                    message=(
                        f"Hello {first_name},\n\n"
                        "Your patient account has been created by the MediCare administrator.\n"
                        f"Login Email: {email}\n\n"
                        "Please log in to book appointments and view prescriptions.\nMediCare Team"
                    ),
                    recipient_email=email,
                )
                messages.success(request, f'Patient "{full_name}" added successfully.')
            except IntegrityError:
                messages.error(request, 'Could not add patient because this email is already registered.')
            return redirect('manage_patients')

        if action == 'delete' and patient_id.isdigit():
            patient = get_object_or_404(PatientProfile, pk=int(patient_id))
            patient_name = str(patient)
            patient.user.delete()
            messages.success(request, f'Patient "{patient_name}" has been deleted.')
            return redirect('manage_patients')

        if action == 'update' and patient_id.isdigit():
            patient = get_object_or_404(PatientProfile, pk=int(patient_id))
            user_profile, _ = UserProfile.objects.get_or_create(user=patient.user, defaults={'role': 'patient'})

            full_name = request.POST.get('full_name', '').strip()
            email = request.POST.get('email', '').strip().lower()
            mobile = request.POST.get('mobile', '').strip()
            password = request.POST.get('password', '')
            gender = request.POST.get('gender', patient.gender)
            blood_group = request.POST.get('blood_group', '').strip()
            address = request.POST.get('address', '').strip()
            emergency_contact = request.POST.get('emergency_contact', '').strip()
            dob = request.POST.get('date_of_birth', '').strip()
            profile_picture = request.FILES.get('profile_picture')

            if full_name and email:
                if User.objects.filter(email__iexact=email).exclude(pk=patient.user.pk).exists():
                    messages.error(request, 'Another account already uses this email.')
                else:
                    first_name, last_name = split_full_name(full_name)
                    patient.user.first_name = first_name
                    patient.user.last_name = last_name
                    patient.user.email = email
                    if password:
                        if len(password) < 8:
                            messages.error(request, 'New password must be at least 8 characters long.')
                            return redirect('manage_patients')
                        patient.user.set_password(password)
                    patient.user.save()

                    user_profile.mobile = mobile
                    if profile_picture:
                        user_profile.profile_picture = profile_picture
                    user_profile.save()

                    patient.gender = gender
                    patient.blood_group = blood_group
                    patient.address = address
                    patient.emergency_contact = emergency_contact
                    if dob:
                        try:
                            patient.date_of_birth = datetime.strptime(dob, '%Y-%m-%d').date()
                        except ValueError:
                            pass
                    patient.save()
                    messages.success(request, f'Updated patient record for {full_name}.')
            else:
                messages.error(request, 'Full name and email are required.')
            return redirect('manage_patients')

    search_query = request.GET.get('q', '').strip()
    patients = PatientProfile.objects.select_related('user', 'user__profile').annotate(
        appointment_count=Count('appointments')
    )
    if search_query:
        for term in search_query.split():
            patients = patients.filter(
                Q(user__first_name__icontains=term)
                | Q(user__last_name__icontains=term)
                | Q(user__email__icontains=term)
                | Q(user__profile__mobile__icontains=term)
                | Q(blood_group__icontains=term)
            )

    edit_patient = None
    edit_id = request.GET.get('edit', '')
    if edit_id.isdigit():
        edit_patient = get_object_or_404(PatientProfile.objects.select_related('user', 'user__profile'), pk=int(edit_id))

    context = {
        'patients': patients,
        'search_query': search_query,
        'edit_patient': edit_patient,
        'gender_choices': PatientProfile.GENDER_CHOICES,
        'blood_group_choices': PatientProfile.BLOOD_GROUP_CHOICES,
    }
    return render(request, 'manage_patients.html', context)


@login_required
def manage_doctors(request):
    """Admin CRUD for adding, editing, approving, and deleting doctors."""
    if get_user_role(request.user) != 'admin':
        messages.error(request, 'Access denied. Administrators only.')
        return redirect_to_dashboard(request.user)

    edit_id = request.GET.get('edit', '')
    edit_doctor = None
    if edit_id.isdigit():
        edit_doctor = get_object_or_404(DoctorProfile.objects.select_related('user', 'user__profile'), pk=int(edit_id))

    if request.method == 'POST':
        action = request.POST.get('action', 'save')
        doctor_id = request.POST.get('doctor_id', '')

        if action == 'delete' and doctor_id.isdigit():
            doctor = get_object_or_404(DoctorProfile, pk=int(doctor_id))
            doc_name = doctor.full_name
            doctor.user.delete()
            messages.success(request, f'Doctor "{doc_name}" deleted.')
            return redirect('manage_doctors')

        if action == 'toggle_approval' and doctor_id.isdigit():
            doctor = get_object_or_404(DoctorProfile, pk=int(doctor_id))
            doctor.is_approved = not doctor.is_approved
            doctor.save()
            state = 'approved' if doctor.is_approved else 'unapproved'
            messages.success(request, f'{doctor.full_name} has been {state}.')
            return redirect('manage_doctors')

        target_doctor = None
        target_user = None
        if doctor_id.isdigit():
            target_doctor = get_object_or_404(DoctorProfile, pk=int(doctor_id))
            target_user = target_doctor.user

        form = AdminDoctorForm(
            request.POST,
            request.FILES,
            instance=target_doctor,
            user_instance=target_user,
        )
        if form.is_valid():
            full_name = form.cleaned_data['full_name']
            first_name, last_name = split_full_name(full_name)
            email = form.cleaned_data['email']
            mobile = form.cleaned_data['mobile']
            password = form.cleaned_data.get('password')
            picture = request.FILES.get('profile_picture')

            try:
                with transaction.atomic():
                    if target_user:
                        target_user.first_name = first_name
                        target_user.last_name = last_name
                        target_user.email = email
                        if password:
                            target_user.set_password(password)
                        target_user.save()
                        user_obj = target_user
                    else:
                        user_obj = User.objects.create_user(
                            username=email,
                            email=email,
                            password=password,
                            first_name=first_name,
                            last_name=last_name,
                        )

                    user_profile, _ = UserProfile.objects.get_or_create(
                        user=user_obj,
                        defaults={'role': 'doctor'},
                    )
                    user_profile.role = 'doctor'
                    user_profile.mobile = mobile
                    if picture:
                        user_profile.profile_picture = picture
                    user_profile.save()

                    doctor = form.save(commit=False)
                    doctor.user = user_obj
                    doctor.save()

                    # Automatically add default weekly availability for newly created doctors
                    # so patients can immediately see and book time slots.
                    if not target_doctor:
                        for wd in range(0, 6):
                            DoctorAvailability.objects.get_or_create(
                                doctor=doctor,
                                weekday=wd,
                                start_time=time(9, 0),
                                end_time=time(13, 0),
                                defaults={'slot_duration': 30, 'is_active': True},
                            )
                            if wd < 5:
                                DoctorAvailability.objects.get_or_create(
                                    doctor=doctor,
                                    weekday=wd,
                                    start_time=time(16, 0),
                                    end_time=time(19, 0),
                                    defaults={'slot_duration': 30, 'is_active': True},
                                )

                msg = f'{doctor.full_name} updated successfully.' if target_doctor else f'{doctor.full_name} added successfully with default Mon–Sat availability slots.'
                messages.success(request, msg)
                return redirect('manage_doctors')
            except IntegrityError:
                messages.error(request, 'A user with this email already exists.')
        else:
            messages.error(request, 'Please correct the errors in the doctor form.')
            edit_doctor = target_doctor
    else:
        form = AdminDoctorForm(
            instance=edit_doctor,
            user_instance=edit_doctor.user if edit_doctor else None,
        )

    doctors = DoctorProfile.objects.select_related('user', 'user__profile', 'department').annotate(
        appointment_count=Count('appointments')
    )
    departments = Department.objects.all()

    context = {
        'form': form,
        'doctors': doctors,
        'departments': departments,
        'edit_doctor': edit_doctor,
    }
    return render(request, 'manage_doctors.html', context)


@login_required
def manage_departments(request):
    """Admin CRUD for medical departments."""
    if get_user_role(request.user) != 'admin':
        messages.error(request, 'Access denied. Administrators only.')
        return redirect_to_dashboard(request.user)

    edit_id = request.GET.get('edit', '')
    edit_department = None
    if edit_id.isdigit():
        edit_department = get_object_or_404(Department, pk=int(edit_id))

    if request.method == 'POST':
        action = request.POST.get('action', 'save')
        dept_id = request.POST.get('department_id', '')

        if action == 'delete' and dept_id.isdigit():
            dept = get_object_or_404(Department, pk=int(dept_id))
            dept_name = dept.name
            dept.delete()
            messages.success(request, f'Department "{dept_name}" deleted.')
            return redirect('manage_departments')

        target_dept = None
        if dept_id.isdigit():
            target_dept = get_object_or_404(Department, pk=int(dept_id))

        form = DepartmentForm(request.POST, instance=target_dept)
        if form.is_valid():
            dept = form.save()
            msg = f'Department "{dept.name}" updated.' if target_dept else f'Department "{dept.name}" added.'
            messages.success(request, msg)
            return redirect('manage_departments')
        else:
            messages.error(request, 'Please fix the errors in the department form.')
            edit_department = target_dept
    else:
        form = DepartmentForm(instance=edit_department)

    departments = Department.objects.annotate(doctor_count=Count('doctors'))

    context = {
        'form': form,
        'departments': departments,
        'edit_department': edit_department,
    }
    return render(request, 'manage_departments.html', context)


@login_required
def manage_appointments(request):
    """Admin view to search, filter, and manage all appointments."""
    if get_user_role(request.user) != 'admin':
        messages.error(request, 'Access denied. Administrators only.')
        return redirect_to_dashboard(request.user)

    appointments = Appointment.objects.select_related(
        'patient', 'patient__user', 'doctor', 'doctor__user', 'department'
    )
    doctors = DoctorProfile.objects.select_related('user').all()

    search_query = request.GET.get('q', '').strip()
    doctor_id = request.GET.get('doctor', '').strip()
    status_filter = request.GET.get('status', '').strip()

    if search_query:
        clean_query = search_query.replace('Dr.', '').replace('dr.', '').strip()
        terms = clean_query.split() if clean_query else [search_query]
        for term in terms:
            appointments = appointments.filter(
                Q(appointment_number__icontains=term)
                | Q(patient__user__first_name__icontains=term)
                | Q(patient__user__last_name__icontains=term)
                | Q(patient__user__email__icontains=term)
                | Q(doctor__user__first_name__icontains=term)
                | Q(doctor__user__last_name__icontains=term)
                | Q(department__name__icontains=term)
            )

    if doctor_id and doctor_id.isdigit():
        appointments = appointments.filter(doctor_id=int(doctor_id))

    if status_filter in dict(Appointment.STATUS_CHOICES):
        appointments = appointments.filter(status=status_filter)

    context = {
        'appointments': appointments,
        'doctors': doctors,
        'search_query': search_query,
        'selected_doctor': doctor_id,
        'status_filter': status_filter,
        'status_choices': Appointment.STATUS_CHOICES,
    }
    return render(request, 'manage_appointments.html', context)


# ---------------------------------------------------------------------------
# Lightweight JSON Endpoints (used by basic JavaScript)
# ---------------------------------------------------------------------------

def get_doctors_by_department(request):
    """Return JSON list of approved doctors filtered by optional department ID."""
    department_id = request.GET.get('department', '').strip()
    doctors = DoctorProfile.objects.filter(is_approved=True).select_related('user', 'department')
    if department_id and department_id.isdigit():
        doctors = doctors.filter(department_id=int(department_id))

    data = [
        {
            'id': doc.id,
            'name': doc.full_name,
            'specialization': doc.specialization,
            'department_id': doc.department_id,
            'department_name': doc.department.name if doc.department else 'General',
            'fee': str(doc.consultation_fee),
        }
        for doc in doctors
    ]
    return JsonResponse({'doctors': data})


def get_available_slots(request):
    """Return JSON list of open time slots for a doctor on a given date."""
    doctor_id = request.GET.get('doctor', '').strip()
    date_str = request.GET.get('date', '').strip()

    if not doctor_id.isdigit() or not date_str:
        return JsonResponse({'slots': [], 'message': 'Please select a doctor and date.'})

    try:
        doctor = DoctorProfile.objects.get(pk=int(doctor_id), is_approved=True)
        selected_date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except (DoctorProfile.DoesNotExist, ValueError):
        return JsonResponse({'slots': [], 'message': 'Invalid doctor or date selected.'})

    if selected_date < timezone.localdate():
        return JsonResponse({'slots': [], 'message': 'Please choose today or a future date.'})

    slots = get_available_slots_for_doctor_date(doctor, selected_date)
    formatted_slots = [
        {'value': slot.strftime('%H:%M'), 'label': slot.strftime('%I:%M %p')}
        for slot in slots
    ]

    if not formatted_slots:
        active_days = list(
            DoctorAvailability.objects.filter(doctor=doctor, is_active=True)
            .order_by('weekday')
            .values_list('weekday', flat=True)
            .distinct()
        )
        if not active_days:
            msg = 'This doctor has not set up weekly availability yet. Please try another doctor or ask admin to add slots.'
        else:
            day_names = dict(DoctorAvailability.WEEKDAY_CHOICES)
            available_label = ', '.join(day_names[d] for d in active_days if d in day_names)
            msg = f'No slots available on {selected_date.strftime("%A")}. Available days: {available_label}.'
        return JsonResponse({'slots': [], 'message': msg})

    return JsonResponse({'slots': formatted_slots, 'message': ''})


def faq_assistant_api(request):
    """
    Optional AI Healthcare FAQ Assistant backend endpoint.
    API keys are stored only in server environment variables.
    Falls back cleanly to predefined MediCare FAQ responses if no API key is set.
    """
    if request.method != 'POST':
        return JsonResponse({'error': 'POST request required.'}, status=405)

    try:
        payload = json.loads(request.body.decode('utf-8'))
        question = str(payload.get('question', '')).strip()
    except (json.JSONDecodeError, UnicodeDecodeError):
        question = request.POST.get('question', '').strip()

    if not question:
        return JsonResponse({'reply': 'Please type a question about MediCare or general wellness.'})

    api_key = getattr(settings, 'AI_API_KEY', '').strip()
    provider = getattr(settings, 'AI_API_PROVIDER', 'gemini').lower()

    system_prompt = (
        "You are MediCare Assistant, a helpful healthcare appointment and general wellness FAQ helper. "
        "Keep answers brief, friendly, and clear. Explain how to use MediCare (booking, cancelling, "
        "viewing prescriptions, finding doctors) and share general wellness tips only. "
        "STRICT RULES: Never diagnose any disease or condition. Never recommend prescription medicines "
        "or dosages. Always include a short medical disclaimer at the end."
    )

    if api_key and provider == 'gemini':
        try:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.0-flash:generateContent?key={api_key}"
            )
            body = {
                "contents": [
                    {
                        "parts": [
                            {"text": f"{system_prompt}\n\nUser question: {question}"}
                        ]
                    }
                ]
            }
            resp = requests.post(url, json=body, timeout=12)
            if resp.status_code == 200:
                data = resp.json()
                answer = data['candidates'][0]['content']['parts'][0]['text'].strip()
                return JsonResponse({'reply': answer, 'source': 'ai'})
        except Exception:
            pass

    if api_key and provider == 'openai':
        try:
            resp = requests.post(
                'https://api.openai.com/v1/chat/completions',
                headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
                json={
                    'model': 'gpt-4o-mini',
                    'messages': [
                        {'role': 'system', 'content': system_prompt},
                        {'role': 'user', 'content': question},
                    ],
                    'max_tokens': 300,
                },
                timeout=12,
            )
            if resp.status_code == 200:
                data = resp.json()
                answer = data['choices'][0]['message']['content'].strip()
                return JsonResponse({'reply': answer, 'source': 'ai'})
        except Exception:
            pass

    return JsonResponse({
        'reply': get_faq_fallback_response(question),
        'source': 'faq',
    })
