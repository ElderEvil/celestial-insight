from django.db import migrations

GUIDE_SLUGS = ("elaria-nightglass", "brother-thalos", "vespera-glint", "sister-morrow")


def set_availability(apps, schema_editor, *, active: bool):
    mentors = apps.get_model("mentors", "Mentor").objects.using(schema_editor.connection.alias)
    mentors.filter(slug__in=GUIDE_SLUGS).update(is_active=active)


def activate(apps, schema_editor):
    set_availability(apps, schema_editor, active=True)


def deactivate(apps, schema_editor):
    set_availability(apps, schema_editor, active=False)


class Migration(migrations.Migration):
    dependencies = [("mentors", "0003_mentor_biography_en_mentor_biography_uk_and_more")]
    operations = [migrations.RunPython(activate, deactivate)]
