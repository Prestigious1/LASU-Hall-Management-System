from django import forms

from hall.models import Facility
from reservations.models import Coupon, DurationType, Reservation, ReservationPurpose


class ReservationCreateForm(forms.ModelForm):
    booking_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}))
    start_time = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time", "class": "form-control"}))
    end_time = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time", "class": "form-control"}))
    facilities = forms.ModelMultipleChoiceField(
        queryset=Facility.objects.filter(is_active=True),
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
    )
    coupon_code = forms.CharField(required=False, max_length=50, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Optional coupon code"}))

    class Meta:
        model = Reservation
        fields = [
            "event_name",
            "purpose",
            "attendees_count",
            "booking_date",
            "start_time",
            "end_time",
            "duration_type",
        ]

    purpose = forms.ChoiceField(choices=ReservationPurpose.choices, widget=forms.Select(attrs={"class": "form-select"}))
    duration_type = forms.ChoiceField(choices=DurationType.choices, widget=forms.Select(attrs={"class": "form-select"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["event_name"].widget.attrs.update({"class": "form-control", "placeholder": "e.g., CSC101 Lecture"})
        self.fields["attendees_count"].widget.attrs.update({"class": "form-control", "min": "0"})

    def clean_coupon_code(self):
        code = (self.cleaned_data.get("coupon_code") or "").strip().upper()
        if not code:
            return ""
        coupon = Coupon.objects.filter(code__iexact=code).first()
        if not coupon:
            raise forms.ValidationError("Invalid coupon code.")
        if not coupon.is_valid():
            raise forms.ValidationError("Coupon is not active/valid.")
        return coupon.code

