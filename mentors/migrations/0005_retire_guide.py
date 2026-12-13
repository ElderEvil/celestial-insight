from django.db import migrations


def set_active(apps, schema_editor, *, active: bool):
    # Deleting a mentor would cascade to the saved readings.
    mentors = apps.get_model("mentors", "Mentor").objects.using(schema_editor.connection.alias)
    mentors.filter(slug="lolly-kiddie").update(is_active=active)


def retire(apps, schema_editor):
    set_active(apps, schema_editor, active=False)


def restore(apps, schema_editor):
    set_active(apps, schema_editor, active=True)


class Migration(migrations.Migration):
    dependencies = [("mentors", "0004_activate_curated_guides")]
    operations = [migrations.RunPython(retire, restore)]
