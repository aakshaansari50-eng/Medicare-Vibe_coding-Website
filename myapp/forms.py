from django import forms
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.utils import timezone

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


ALLOWED_IMAGE_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.webp')
MAX_IMAGE_SIZE = 2 * 1024 * 1024  # 2 MB


def validate_image_file(image):
    """Reusable image upload validator for profile pictures."""
    if not image:
        return image
    if image.size > MAX_IMAGE_SIZE:
        raise ValidationError('Image file size must be less than 2 MB.')
    name = image.name.lower()
    if not name.endswith(ALLOWED_IMAGE_EXTENSIONS):
        raise ValidationError('Only JPG, JPEG, PNG, and WEBP images are allowed.')
    return image


class PatientRegistrationForm(forms.Form):
    """Registration form for new patients."""

    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter your full name'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Enter your email address'}),
    )
    mobile = forms.CharField(
        max_length=15,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '10-digit mobile number'}),
    )
    date_of_birth = forms.DateField(
        widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
    )
    gender = forms.ChoiceField(
        choices=PatientProfile.GENDER_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    address = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Enter your address'}),
    )
    password = forms.CharField(
        min_length=8,
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Create a strong password'}),
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Confirm your password'}),
    )
    profile_picture = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
    )

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists() or User.objects.filter(username__iexact=email).exists():
            raise ValidationError('An account with this email address already exists.')
        return email

    def clean_mobile(self):
        mobile = self.cleaned_data['mobile'].strip()
        digits = mobile.lstrip('+')
        if not digits.isdigit() or not (10 <= len(digits) <= 15):
            raise ValidationError('Enter a valid mobile number (10 to 15 digits).')
        return mobile

    def clean_date_of_birth(self):
        dob = self.cleaned_data['date_of_birth']
        if dob > timezone.localdate():
            raise ValidationError('Date of birth cannot be in the future.')
        return dob

    def clean_profile_picture(self):
        return validate_image_file(self.cleaned_data.get('profile_picture'))

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')
        if password and confirm_password and password != confirm_password:
            self.add_error('confirm_password', 'Passwords do not match.')
        return cleaned_data


class PatientProfileForm(forms.ModelForm):
    """ModelForm for updating patient profile details."""

    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control'}),
    )
    mobile = forms.CharField(
        max_length=15,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    profile_picture = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
    )

    class Meta:
        model = PatientProfile
        fields = ['date_of_birth', 'gender', 'blood_group', 'address', 'emergency_contact']
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'gender': forms.Select(attrs={'class': 'form-select'}),
            'blood_group': forms.Select(attrs={'class': 'form-select'}),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'emergency_contact': forms.TextInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        self.user_instance = kwargs.pop('user_instance', None)
        super().__init__(*args, **kwargs)
        if self.user_instance:
            self.fields['full_name'].initial = self.user_instance.get_full_name() or self.user_instance.username
            self.fields['email'].initial = self.user_instance.email
            if hasattr(self.user_instance, 'profile'):
                self.fields['mobile'].initial = self.user_instance.profile.mobile

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.user_instance:
            qs = qs.exclude(pk=self.user_instance.pk)
        if qs.exists():
            raise ValidationError('This email is already used by another account.')
        return email

    def clean_mobile(self):
        mobile = self.cleaned_data['mobile'].strip()
        digits = mobile.lstrip('+')
        if not digits.isdigit() or not (10 <= len(digits) <= 15):
            raise ValidationError('Enter a valid mobile number (10 to 15 digits).')
        return mobile

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get('date_of_birth')
        if dob and dob > timezone.localdate():
            raise ValidationError('Date of birth cannot be in the future.')
        return dob

    def clean_profile_picture(self):
        return validate_image_file(self.cleaned_data.get('profile_picture'))


class DoctorProfileForm(forms.ModelForm):
    """ModelForm for doctors to update their own profile."""

    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control'}),
    )
    mobile = forms.CharField(
        max_length=15,
        widget=forms.TextInput(attrs={'class': 'form-control'}),
    )
    profile_picture = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
    )

    class Meta:
        model = DoctorProfile
        fields = [
            'department',
            'specialization',
            'qualification',
            'experience_years',
            'consultation_fee',
            'about',
        ]
        widgets = {
            'department': forms.Select(attrs={'class': 'form-select'}),
            'specialization': forms.TextInput(attrs={'class': 'form-control'}),
            'qualification': forms.TextInput(attrs={'class': 'form-control'}),
            'experience_years': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'consultation_fee': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'step': '0.01'}),
            'about': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        self.user_instance = kwargs.pop('user_instance', None)
        super().__init__(*args, **kwargs)
        self.fields['department'].queryset = Department.objects.filter(is_active=True)
        if self.user_instance:
            self.fields['full_name'].initial = self.user_instance.get_full_name() or self.user_instance.username
            self.fields['email'].initial = self.user_instance.email
            if hasattr(self.user_instance, 'profile'):
                self.fields['mobile'].initial = self.user_instance.profile.mobile

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.user_instance:
            qs = qs.exclude(pk=self.user_instance.pk)
        if qs.exists():
            raise ValidationError('This email is already used by another account.')
        return email

    def clean_profile_picture(self):
        return validate_image_file(self.cleaned_data.get('profile_picture'))


class AdminDoctorForm(forms.ModelForm):
    """Form used by admins to create or edit doctor accounts."""

    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Ananya Sharma'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'doctor@medicare.local'}),
    )
    mobile = forms.CharField(
        max_length=15,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '10-digit mobile number'}),
    )
    password = forms.CharField(
        required=False,
        min_length=8,
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Password (required for new doctor)'}),
    )
    profile_picture = forms.ImageField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
    )

    class Meta:
        model = DoctorProfile
        fields = [
            'department',
            'specialization',
            'qualification',
            'experience_years',
            'consultation_fee',
            'about',
            'is_approved',
        ]
        widgets = {
            'department': forms.Select(attrs={'class': 'form-select'}),
            'specialization': forms.TextInput(attrs={'class': 'form-control'}),
            'qualification': forms.TextInput(attrs={'class': 'form-control'}),
            'experience_years': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
            'consultation_fee': forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'step': '0.01'}),
            'about': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'is_approved': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        self.user_instance = kwargs.pop('user_instance', None)
        super().__init__(*args, **kwargs)
        if self.user_instance:
            self.fields['full_name'].initial = self.user_instance.get_full_name() or self.user_instance.username
            self.fields['email'].initial = self.user_instance.email
            if hasattr(self.user_instance, 'profile'):
                self.fields['mobile'].initial = self.user_instance.profile.mobile

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.user_instance:
            qs = qs.exclude(pk=self.user_instance.pk)
        if qs.exists():
            raise ValidationError('A user with this email already exists.')
        return email

    def clean_password(self):
        password = self.cleaned_data.get('password')
        if not self.user_instance and not password:
            raise ValidationError('Password is required when adding a new doctor.')
        return password

    def clean_profile_picture(self):
        return validate_image_file(self.cleaned_data.get('profile_picture'))


class DepartmentForm(forms.ModelForm):
    """ModelForm for adding and editing medical departments."""

    class Meta:
        model = Department
        fields = ['name', 'description', 'icon', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Cardiology'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'icon': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'bi-heart-pulse'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class DoctorAvailabilityForm(forms.ModelForm):
    """ModelForm for doctors to add or update availability windows."""

    class Meta:
        model = DoctorAvailability
        fields = ['weekday', 'start_time', 'end_time', 'slot_duration', 'is_active']
        widgets = {
            'weekday': forms.Select(attrs={'class': 'form-select'}),
            'start_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'end_time': forms.TimeInput(attrs={'class': 'form-control', 'type': 'time'}),
            'slot_duration': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class AppointmentBookingForm(forms.ModelForm):
    """ModelForm used by patients to book an appointment."""

    class Meta:
        model = Appointment
        fields = ['department', 'doctor', 'appointment_date', 'appointment_time', 'reason']
        widgets = {
            'department': forms.Select(attrs={'class': 'form-select', 'id': 'id_department'}),
            'doctor': forms.Select(attrs={'class': 'form-select', 'id': 'id_doctor'}),
            'appointment_date': forms.DateInput(
                attrs={'class': 'form-control', 'type': 'date', 'id': 'id_appointment_date'}
            ),
            'appointment_time': forms.HiddenInput(attrs={'id': 'id_appointment_time'}),
            'reason': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'placeholder': 'Briefly describe your symptoms or reason for visiting...',
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['department'].queryset = Department.objects.filter(is_active=True)
        self.fields['doctor'].queryset = DoctorProfile.objects.filter(is_approved=True).select_related(
            'user', 'department'
        )
        self.fields['appointment_date'].widget.attrs['min'] = timezone.localdate().isoformat()

    def clean_appointment_date(self):
        appointment_date = self.cleaned_data['appointment_date']
        if appointment_date < timezone.localdate():
            raise ValidationError('Please select today or a future date.')
        return appointment_date


class PrescriptionForm(forms.ModelForm):
    """ModelForm for doctors to write clinical notes and attach optional files."""

    class Meta:
        model = Prescription
        fields = ['diagnosis', 'instructions', 'attachment', 'prescription_date']
        widgets = {
            'diagnosis': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'placeholder': 'Enter clinical diagnosis or notes...',
                }
            ),
            'instructions': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'placeholder': 'Follow-up advice, diet, rest, precautions...',
                }
            ),
            'attachment': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'prescription_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }


class PrescriptionMedicineForm(forms.ModelForm):
    """ModelForm for individual medicine entries inside a prescription."""

    class Meta:
        model = PrescriptionMedicine
        fields = ['medicine_name', 'dosage', 'frequency', 'duration', 'notes']
        widgets = {
            'medicine_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Paracetamol'}),
            'dosage': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 500 mg'}),
            'frequency': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. Twice daily'}),
            'duration': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 5 days'}),
            'notes': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Optional (after food)'}),
        }


class ContactForm(forms.Form):
    """Simple contact form on the public Contact page."""

    name = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your full name'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Your email address'}),
    )
    subject = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'How can we help you?'}),
    )
    message = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Write your message here...'}),
    )
