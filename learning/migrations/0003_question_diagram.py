from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("learning", "0002_attemptquestion"),
    ]

    operations = [
        migrations.AddField(
            model_name="question",
            name="diagram",
            field=models.CharField(
                blank=True,
                default="",
                help_text="Необязательный путь к SVG внутри static, например geometry/angles-01.svg.",
                max_length=100,
            ),
        ),
    ]
