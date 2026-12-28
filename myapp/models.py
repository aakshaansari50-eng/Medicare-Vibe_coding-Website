import uuid
from datetime import datetime, timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


phone_validator = RegexValidator(
    regex=r'^\+?[0-9]{10,15}$',
    message='Enter a valid mobile number (10 to 15 digits).',
)


class UserProfile(models.Model):
    """Stores the role, phone number, and profile image for every User."""

    ROLE_CHOICES = [
        ('patient', 'Patient'),
        ('doctor', 'Doctor'),
        ('admin', 'Admin'),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
    )
    role = models.CharField(
        max_length=15,
        choices=ROLE_CHOICES,
        default='patient',
    )
    mobile = models.CharField(
        max_length=15,
        validators=[phone_validator],
        blank=True,
    )
    profile_picture = models.ImageField(
        upload_to='profile/',
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.get_role_display()})"


class Department(models.Model):
    """Medical departments / specialties offered by MediCare."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    icon = models.CharField(
        max_length=50,
        default='bi-heart-pulse',
        help_text='Bootstrap icon class, e.g. bi-heart-pulse',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class DoctorProfile(models.Model):
    """Extended profile details for users with the doctor role."""

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='doctor_profile',
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='doctors',
    )
    specialization = models.CharField(max_length=120)
    qualification = models.CharField(max_length=150)
    experience_years = models.PositiveIntegerField(default=0)
    consultation_fee = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        default=500.00,
    )
    about = models.TextField(blank=True)
    is_approved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['user__first_name', 'user__last_name']

    def __str__(self):
        full_name = self.user.get_full_name() or self.user.username
        return f"Dr. {full_name} - {self.specialization}"

    @property
    def full_name(self):
        name = self.user.get_full_name() or self.user.username
        return name if name.startswith('Dr.') else f"Dr. {name}"


class PatientProfile(models.Model):
    """Extended profile details for users with the patient role."""

    GENDER_CHOICES = [
        ('Male', 'Male'),
        ('Female', 'Female'),
        ('Other', 'Other'),
    ]

    BLOOD_GROUP_CHOICES = [
        ('', 'Select Blood Group'),
        ('A+', 'A+'),
        ('A-', 'A-'),
        ('B+', 'B+'),
        ('B-', 'B-'),
        ('AB+', 'AB+'),
        ('AB-', 'AB-'),
        ('O+', 'O+'),
        ('O-', 'O-'),
    ]

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='patient_profile',
    )
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default='Male')
    blood_group = models.CharField(
        max_length=5,
        choices=BLOOD_GROUP_CHOICES,
        blank=True,
    )
    address = models.TextField(blank=True)
    emergency_contact = models.CharField(max_length=15, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.user.get_full_name() or self.user.username

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today = timezone.localdate()
        return (
            today.year
            - self.date_of_birth.year
            - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
        )


class DoctorAvailability(models.Model):
    """Weekly schedule defining when a doctor accepts appointments."""

    WEEKDAY_CHOICES = [
        (0, 'Monday'),
        (1, 'Tuesday'),
        (2, 'Wednesday'),
        (3, 'Thursday'),
        (4, 'Friday'),
        (5, 'Saturday'),
        (6, 'Sunday'),
    ]

    SLOT_DURATION_CHOICES = [
        (15, '15 Minutes'),
        (20, '20 Minutes'),
        (30, '30 Minutes'),
        (45, '45 Minutes'),
        (60, '60 Minutes'),
    ]

    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.CASCADE,
        related_name='availabilities',
    )
    weekday = models.IntegerField(choices=WEEKDAY_CHOICES)
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_duration = models.PositiveIntegerField(
        choices=SLOT_DURATION_CHOICES,
        default=30,
        help_text='Duration of each appointment slot in minutes',
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['weekday', 'start_time']
        verbose_name_plural = 'Doctor Availabilities'
        constraints = [
            models.UniqueConstraint(
                fields=['doctor', 'weekday', 'start_time', 'end_time'],
                name='unique_doctor_availability_window',
            )
        ]

    def clean(self):
        super().clean()
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError('End time must be later than start time.')
        if self.slot_duration and self.slot_duration < 10:
            raise ValidationError('Slot duration must be at least 10 minutes.')

    def get_time_slots(self):
        """Return a list of slot start times inside this availability window."""
        slots = []
        base_date = datetime(2000, 1, 1)
        current = datetime.combine(base_date, self.start_time)
        limit = datetime.combine(base_date, self.end_time)
        delta = timedelta(minutes=self.slot_duration)

        while current + delta <= limit:
            slots.append(current.time())
            current += delta
        return slots

    def __str__(self):
        return (
            f"{self.doctor.full_name} - {self.get_weekday_display()} "
            f"({self.start_time.strftime('%H:%M')} - {self.end_time.strftime('%H:%M')})"
        )


class Appointment(models.Model):
    """Represents a healthcare appointment booked by a patient with a doctor."""

    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Confirmed', 'Confirmed'),
        ('Rejected', 'Rejected'),
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled'),
    ]

    ACTIVE_STATUSES = ['Pending', 'Confirmed', 'Completed']

    appointment_number = models.CharField(max_length=25, unique=True, blank=True)
    patient = models.ForeignKey(
        PatientProfile,
        on_delete=models.CASCADE,
        related_name='appointments',
    )
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.CASCADE,
        related_name='appointments',
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='appointments',
    )
    appointment_date = models.DateField()
    appointment_time = models.TimeField()
    reason = models.TextField()
    status = models.CharField(
        max_length=15,
        choices=STATUS_CHOICES,
        default='Pending',
    )
    doctor_notes = models.TextField(blank=True)

    # Active slot lock prevents double booking at the MySQL level while
    # allowing cancelled or rejected slots (NULL) to be re-booked.
    slot_lock_key = models.CharField(
        max_length=60,
        unique=True,
        null=True,
        blank=True,
        editable=False,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-appointment_date', '-appointment_time']

    def generate_appointment_number(self):
        date_part = timezone.localdate().strftime('%Y%m%d')
        short_id = uuid.uuid4().hex[:6].upper()
        return f"MC-{date_part}-{short_id}"

    def build_slot_lock_key(self):
        if self.status in self.ACTIVE_STATUSES and self.doctor_id and self.appointment_date and self.appointment_time:
            time_str = self.appointment_time.strftime('%H%M')
            return f"D{self.doctor_id}-{self.appointment_date.isoformat()}-{time_str}"
        return None

    def clean(self):
        super().clean()
        if self.appointment_date and not self.pk and self.appointment_date < timezone.localdate():
            raise ValidationError('Appointment date cannot be in the past.')

    def save(self, *args, **kwargs):
        if not self.appointment_number:
            number = self.generate_appointment_number()
            while Appointment.objects.filter(appointment_number=number).exists():
                number = self.generate_appointment_number()
            self.appointment_number = number

        if not self.department and self.doctor_id and self.doctor.department_id:
            self.department = self.doctor.department

        self.slot_lock_key = self.build_slot_lock_key()
        super().save(*args, **kwargs)

    @property
    def can_cancel(self):
        return self.status in ['Pending', 'Confirmed'] and self.appointment_date >= timezone.localdate()

    def __str__(self):
        return f"{self.appointment_number} - {self.patient} with {self.doctor.full_name}"


class Prescription(models.Model):
    """Clinical prescription created by a doctor for a patient appointment."""

    appointment = models.OneToOneField(
        Appointment,
        on_delete=models.CASCADE,
        related_name='prescription',
    )
    patient = models.ForeignKey(
        PatientProfile,
        on_delete=models.CASCADE,
        related_name='prescriptions',
    )
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.CASCADE,
        related_name='prescriptions',
    )
    diagnosis = models.TextField()
    instructions = models.TextField(blank=True)
    attachment = models.FileField(
        upload_to='prescriptions/',
        blank=True,
        null=True,
    )
    prescription_date = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-prescription_date', '-created_at']

    def __str__(self):
        return f"Prescription for {self.patient} ({self.appointment.appointment_number})"


class PrescriptionMedicine(models.Model):
    """Individual medicine line item inside a prescription."""

    prescription = models.ForeignKey(
        Prescription,
        on_delete=models.CASCADE,
        related_name='medicines',
    )
    medicine_name = models.CharField(max_length=150)
    dosage = models.CharField(max_length=80, help_text='e.g. 500 mg')
    frequency = models.CharField(max_length=100, help_text='e.g. Twice daily after meals')
    duration = models.CharField(max_length=80, help_text='e.g. 5 days')
    notes = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f"{self.medicine_name} ({self.dosage})"
