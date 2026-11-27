import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("drivers", "0006_alter_driver_status"),
        ("fuel", "0004_fuel_refill_time"),
    ]

    operations = [
        migrations.AddField(
            model_name="fuel",
            name="assigned_driver",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="direct_fuel_records",
                to="drivers.driver",
            ),
        ),
    ]
