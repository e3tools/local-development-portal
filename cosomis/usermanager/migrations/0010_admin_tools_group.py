from django.db import migrations

GROUP = "Outils d'administration"  # usermanager.access.ADMIN_TOOLS_GROUP


def create_group(apps, schema_editor):
    apps.get_model("auth", "Group").objects.get_or_create(name=GROUP)


def delete_group(apps, schema_editor):
    apps.get_model("auth", "Group").objects.filter(name=GROUP).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("usermanager", "0009_alter_usertoken_expires_at_and_more"),
    ]

    operations = [migrations.RunPython(create_group, delete_group)]
