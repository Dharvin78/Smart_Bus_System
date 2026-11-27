from decimal import Decimal
from io import BytesIO

from django import forms
from django.core.validators import MinValueValidator
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.fuel.forms import FuelForm
from .models import Maintenance


class ReceiptUploadForm(forms.Form):
    image = forms.FileField(widget=forms.FileInput(attrs={
        "class": "form-control", "accept": "image/jpeg,image/png,image/webp",
    }))

    def clean_image(self):
        upload = self.cleaned_data["image"]
        if upload.size > 12 * 1024 * 1024:
            raise forms.ValidationError("Use an image under 12 MB.")

        try:
            with Image.open(upload) as source:
                if source.format not in {"JPEG", "PNG", "WEBP"}:
                    raise forms.ValidationError("Upload a JPEG, PNG, or WebP image.")
                if source.width * source.height > 32_000_000:
                    raise forms.ValidationError("Use an image below 32 megapixels.")
                image = ImageOps.exif_transpose(source)
                image.thumbnail((2800, 2800))
                rgba = image.convert("RGBA")
                result = Image.new("RGB", rgba.size, "white")
                result.paste(rgba, mask=rgba.getchannel("A"))
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
            raise forms.ValidationError("The receipt image could not be opened.") from exc

        buffer = BytesIO()
        result.save(buffer, "JPEG", quality=90)
        return buffer.getvalue()


class MaintenanceReceiptForm(forms.ModelForm):
    class Meta:
        model = Maintenance
        fields = [
            "maintenance_type", "workshop", "service_date", "start_time",
            "next_service_date", "next_service_mileage", "mileage", "cost",
            "needs_maintenance", "remarks",
        ]
        labels = {"mileage": "Mileage (km)", "cost": "Total paid (RM)"}
        widgets = {
            "maintenance_type": forms.Select(attrs={"class": "form-select"}),
            "workshop": forms.TextInput(attrs={"class": "form-control"}),
            "service_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"),
            "start_time": forms.TimeInput(format="%H:%M", attrs={"class": "form-control", "type": "time"}),
            "next_service_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"),
            "next_service_mileage": forms.NumberInput(attrs={"class": "form-control", "min": "0", "placeholder": "Optional"}),
            "mileage": forms.NumberInput(attrs={"class": "form-control", "min": "0"}),
            "cost": forms.NumberInput(attrs={"class": "form-control", "min": "0", "step": "0.01"}),
            "needs_maintenance": forms.Select(attrs={"class": "form-select"}),
            "remarks": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Remarks (optional)"}),
        }
        help_texts = {
            "next_service_mileage": "Optional. Leave blank when the maintenance does not have a mileage-based next service.",
        }

    def clean_cost(self):
        cost = self.cleaned_data["cost"]
        MinValueValidator(Decimal("0"))(cost)
        return cost

    def clean_service_date(self):
        return self.cleaned_data["service_date"]

    def clean(self):
        cleaned_data = super().clean()
        service_date = cleaned_data.get("service_date")
        next_service_date = cleaned_data.get("next_service_date")
        if service_date and next_service_date and next_service_date < service_date:
            self.add_error("next_service_date", "Next service date cannot be earlier than the service date.")
        if next_service_date and next_service_date <= timezone.localdate():
            self.add_error("next_service_date", "Next service date must be after today.")
        return cleaned_data


class FuelReceiptForm(FuelForm):
    receipt_total = forms.DecimalField(
        label="Total paid (RM)", max_digits=10, decimal_places=2, min_value=Decimal("0.01"),
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0.01"}),
    )

    class Meta(FuelForm.Meta):
        fields = ["fuel_type", "refill_date", "refill_time", "litres", "price_per_litre", "receipt_total", "fuel_station", "mileage", "remarks"]
        labels = {"mileage": "Mileage (km)", "price_per_litre": "Price per litre (RM)"}


class FuelMileageForm(forms.Form):
    mileage = forms.IntegerField(
        label="Vehicle odometer reading (km)", min_value=0, max_value=2147483647,
        widget=forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"}),
    )

    def __init__(self, *args, label=None, **kwargs):
        super().__init__(*args, **kwargs)
        if label:
            self.fields["mileage"].label = label


class MaintenanceMileageForm(forms.Form):
    current_mileage = forms.IntegerField(
        label="Current vehicle mileage (km)", min_value=0, max_value=2147483647,
        widget=forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"}),
    )
    next_service_mileage = forms.IntegerField(
        label="Next service mileage (km, optional)", min_value=0, max_value=2147483647,
        required=False,
        widget=forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric", "placeholder": "Leave blank if not mileage-based"}),
    )

    def clean(self):
        cleaned_data = super().clean()
        current_mileage = cleaned_data.get("current_mileage")
        next_service_mileage = cleaned_data.get("next_service_mileage")
        if (
            current_mileage is not None
            and next_service_mileage is not None
            and next_service_mileage <= current_mileage
        ):
            self.add_error("next_service_mileage", "Next service mileage must be greater than the current mileage.")
        return cleaned_data
