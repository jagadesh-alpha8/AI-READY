from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("assessments", "0010_readiness_plan_pace_chosen"),
    ]

    operations = [
        migrations.AddField(
            model_name="readinessplan",
            name="written_plan_id",
            field=models.CharField(blank=True, max_length=64),
        ),
    ]
