from django.contrib import admin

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


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'mobile', 'created_at')
    list_filter = ('role',)
    search_fields = ('user__username', 'user__email', 'user__first_name', 'mobile')


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name',)


@admin.register(DoctorProfile)
class DoctorProfileAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'department', 'specialization', 'experience_years', 'consultation_fee', 'is_approved')
    list_filter = ('department', 'is_approved')
    search_fields = ('user__first_name', 'user__last_name', 'specialization', 'qualification')


@admin.register(PatientProfile)
class PatientProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'gender', 'date_of_birth', 'blood_group', 'created_at')
    list_filter = ('gender', 'blood_group')
    search_fields = ('user__first_name', 'user__last_name', 'user__email')


@admin.register(DoctorAvailability)
class DoctorAvailabilityAdmin(admin.ModelAdmin):
    list_display = ('doctor', 'weekday', 'start_time', 'end_time', 'slot_duration', 'is_active')
    list_filter = ('weekday', 'is_active')
    search_fields = ('doctor__user__first_name', 'doctor__user__last_name')


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ('appointment_number', 'patient', 'doctor', 'appointment_date', 'appointment_time', 'status')
    list_filter = ('status', 'appointment_date', 'department')
    search_fields = ('appointment_number', 'patient__user__first_name', 'doctor__user__first_name')


class PrescriptionMedicineInline(admin.TabularInline):
    model = PrescriptionMedicine
    extra = 1


@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    list_display = ('appointment', 'patient', 'doctor', 'prescription_date')
    list_filter = ('prescription_date',)
    search_fields = ('appointment__appointment_number', 'patient__user__first_name', 'doctor__user__first_name')
    inlines = [PrescriptionMedicineInline]


@admin.register(PrescriptionMedicine)
class PrescriptionMedicineAdmin(admin.ModelAdmin):
    list_display = ('medicine_name', 'prescription', 'dosage', 'frequency', 'duration')
    search_fields = ('medicine_name',)
