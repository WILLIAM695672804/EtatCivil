from django.db import migrations

PERMISSIONS = [
    ("TRAITER_DEMANDES", "Traiter les demandes (changer le statut)"),
    ("RENDRE_ACTE_DISPONIBLE", "Établir l'acte et le rendre disponible"),
    ("GERER_RENDEZVOUS", "Gérer les rendez-vous et les disponibilités"),
    ("VALIDER_JUSTIFICATIF", "Valider les justificatifs de décès et de divorce"),
]


def creer(apps, schema_editor):
    Permission = apps.get_model("comptes", "Permission")
    for code, libelle in PERMISSIONS:
        Permission.objects.update_or_create(code=code, defaults={"libelle": libelle})


class Migration(migrations.Migration):
    dependencies = [("comptes", "0002_initial")]
    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
