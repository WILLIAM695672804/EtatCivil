"""Journaux de traçabilité en lecture seule pour le super administrateur (BF9, RG12) : agents et ses propres actions."""
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes

from apps.comptes.permissions import EstSuperAdmin

from .models import EntreeJournal, TypeAuteur


class EntreeJournalSerializer(serializers.ModelSerializer):
    auteur = serializers.CharField(source="auteur.username")
    auteur_nom = serializers.CharField(source="auteur.nom_affiche")

    class Meta:
        model = EntreeJournal
        fields = ["id", "horodatage", "auteur", "auteur_nom", "action", "objet_type", "objet_reference", "details"]


@api_view(["GET"])
@permission_classes([EstSuperAdmin])
def journal_agents(request):
    from apps.registre.api import _paginer
    qs = EntreeJournal.objects.filter(type_auteur=TypeAuteur.AGENT).select_related("auteur")
    p = request.query_params
    if p.get("agent"):
        qs = qs.filter(auteur__username__iexact=p["agent"])
    if p.get("action"):
        qs = qs.filter(action=p["action"])
    if p.get("du"):
        qs = qs.filter(horodatage__date__gte=p["du"])
    if p.get("au"):
        qs = qs.filter(horodatage__date__lte=p["au"])
    if p.get("q"):
        qs = qs.filter(objet_reference__icontains=p["q"])
    return _paginer(request, qs, EntreeJournalSerializer)


@api_view(["GET"])
@permission_classes([EstSuperAdmin])
def journal_super_admin(request):
    """Journal des actions du super administrateur connecté, en lecture seule (BF9, RG12)."""
    from apps.registre.api import _paginer
    qs = EntreeJournal.objects.filter(type_auteur=TypeAuteur.ADMIN, auteur=request.user).select_related("auteur")
    p = request.query_params
    if p.get("action"):
        qs = qs.filter(action=p["action"])
    if p.get("du"):
        qs = qs.filter(horodatage__date__gte=p["du"])
    if p.get("au"):
        qs = qs.filter(horodatage__date__lte=p["au"])
    if p.get("q"):
        qs = qs.filter(objet_reference__icontains=p["q"])
    return _paginer(request, qs, EntreeJournalSerializer)
