"""Interface d'administration Django (outil de développement, lecture seule pour le registre)."""
from django.contrib import admin

from .models import Acte, Demande, Mariage, Personne


class LectureSeule(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Personne)
class PersonneAdmin(LectureSeule):
    list_display = ("nom", "prenoms", "sexe", "date_naissance", "numero_cni", "est_decede")
    search_fields = ("nom", "prenoms", "numero_cni")


@admin.register(Mariage)
class MariageAdmin(LectureSeule):
    list_display = ("numero_mariage", "epoux", "epouse", "regime", "etat")
    list_filter = ("etat", "regime")


@admin.register(Demande)
class DemandeAdmin(LectureSeule):
    list_display = ("reference", "type_acte", "statut", "demandeur", "date_depot")
    list_filter = ("type_acte", "statut")
    search_fields = ("reference",)


@admin.register(Acte)
class ActeAdmin(LectureSeule):
    list_display = ("numero_acte", "type_acte", "date_etablissement", "est_disponible")
