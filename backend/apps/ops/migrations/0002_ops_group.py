# Creates the "Ops" group (CLAUDE.md D16: ops permissions use Django's
# own groups once the ops tools exist). A staff account in this group
# can read everything an investigation needs and take the ops actions,
# but can't edit any record or touch accounts. Safe to re-run: it only
# ever adds the permissions below to the group.
from django.contrib.auth.management import create_permissions
from django.db import migrations

GROUP = "Ops"

# (app label, codename). view_* is read-only access in the admin.
PERMISSIONS = [
    ("deals", "view_deal"),
    ("deals", "view_dealparty"),
    ("deals", "view_dealterms"),
    ("deals", "view_dealevent"),
    ("vehicles", "view_vehicle"),
    ("vehicles", "view_titlecheck"),
    ("identity", "view_verificationrequest"),
    ("documents", "view_document"),
    ("documents", "view_signature"),
    ("payments", "view_ledgeraccount"),
    ("payments", "view_ledgertransaction"),
    ("payments", "view_ledgerentry"),
    ("payments", "view_escrowtransaction"),
    ("payments", "view_reconciliationissue"),
    ("payments", "resolve_reconciliationissue"),
    ("integrations", "view_outboxmessage"),
    ("integrations", "retry_outboxmessage"),
    ("integrations", "view_inboundwebhook"),
    ("integrations", "reprocess_inboundwebhook"),
    ("ops", "view_opsdeal"),
    ("ops", "add_ops_note"),
    ("ops", "open_dispute"),
    ("ops", "refund_buyer"),
    ("ops", "cancel_deal"),
    ("ops", "expire_deal"),
]


def create_ops_group(apps, schema_editor):
    # Django normally creates permissions after all migrations finish, so
    # on a fresh database they don't exist yet at this point. Make them now.
    for app_config in apps.get_app_configs():
        app_config.models_module = True
        create_permissions(app_config, apps=apps, verbosity=0)
        app_config.models_module = None

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    group, _ = Group.objects.get_or_create(name=GROUP)
    for app_label, codename in PERMISSIONS:
        group.permissions.add(Permission.objects.get(content_type__app_label=app_label, codename=codename))


def remove_ops_group(apps, schema_editor):
    apps.get_model("auth", "Group").objects.filter(name=GROUP).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("ops", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("deals", "0003_remove_deal_documents_fully_signed_at_and_more"),
        ("vehicles", "0001_initial"),
        ("identity", "0001_initial"),
        ("documents", "0001_initial"),
        ("payments", "0003_reconciliationissue"),
        ("integrations", "0002_permissions"),
    ]

    operations = [migrations.RunPython(create_ops_group, remove_ops_group)]
