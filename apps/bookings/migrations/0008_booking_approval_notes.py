from django.db import migrations, models


def separate_legacy_approval_notes(apps, schema_editor):
    Booking = apps.get_model("bookings", "Booking")
    marker = "\nApproval notes: "

    for booking in Booking.objects.exclude(remarks="").iterator():
        remarks = booking.remarks or ""
        if marker in remarks:
            customer_comments, approval_notes = remarks.rsplit(marker, 1)
        elif remarks.startswith("Approval notes: "):
            customer_comments = ""
            approval_notes = remarks[len("Approval notes: "):]
        else:
            continue

        booking.remarks = customer_comments
        booking.approval_notes = approval_notes
        booking.save(update_fields=["remarks", "approval_notes"])


def merge_approval_notes(apps, schema_editor):
    Booking = apps.get_model("bookings", "Booking")

    for booking in Booking.objects.exclude(approval_notes="").iterator():
        if booking.remarks:
            booking.remarks = f"{booking.remarks}\nApproval notes: {booking.approval_notes}"
        else:
            booking.remarks = f"Approval notes: {booking.approval_notes}"
        booking.save(update_fields=["remarks"])


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0007_booking_cancellation_charge_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="booking",
            name="approval_notes",
            field=models.TextField(
                blank=True,
                default="",
                help_text="Internal approval notes entered by an Owner or Admin.",
            ),
        ),
        migrations.RunPython(
            separate_legacy_approval_notes,
            merge_approval_notes,
        ),
    ]
