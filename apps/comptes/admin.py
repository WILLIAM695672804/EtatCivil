from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Permission, Utilisateur


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    list_display = ("username", "nom_affiche", "role", "statut_compte", "date_creation")
    list_filter = ("role", "statut_compte")
    fieldsets = UserAdmin.fieldsets + (
        ("État civil", {"fields": ("role", "statut_compte", "telephone", "personne", "permissions_agent", "cree_par")}),
    )
    raw_id_fields = ("personne", "cree_par")


admin.site.register(Permission)
