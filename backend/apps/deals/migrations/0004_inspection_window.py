# The inspection window and the return-before-refund rule (CLAUDE.md
# D18). Terms agreed before this existed get the 48 hours the owner set,
# the same default settings.INSPECTION_WINDOW_HOURS has.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("deals", "0003_remove_deal_documents_fully_signed_at_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="deal",
            name="release_due_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="deal",
            name="auto_release_requested_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="deal",
            name="seller_confirmed_return_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="dealterms",
            name="inspection_window_hours",
            field=models.PositiveIntegerField(default=48),
            preserve_default=False,
        ),
    ]
