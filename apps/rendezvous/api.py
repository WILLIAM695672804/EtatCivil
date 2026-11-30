"""API des rendez-vous (BF4)."""
from datetime import timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.comptes.permissions import EstAgent, EstAgentOuCitoyen, EstCitoyen
from apps.registre.models import Demande

from . import services
from .models import Creneau, RendezVous, StatutRdv


class CreneauSerializer(serializers.ModelSerializer):
    places_restantes = serializers.IntegerField(read_only=True)
    nb_reservations = serializers.IntegerField(read_only=True)
    date_iso = serializers.DateField(source="date", format="iso-8601", read_only=True)

    class Meta:
        model = Creneau
        fields = ["id", "date", "date_iso", "heure_debut", "heure_fin", "capacite", "centre", "places_restantes", "nb_reservations"]


class RendezVousSerializer(serializers.ModelSerializer):
    creneau = CreneauSerializer()
    reference_demande = serializers.CharField(source="demande.reference")
    libelle_demande = serializers.CharField(source="demande.libelle")
    statut_libelle = serializers.CharField(source="get_statut_display")
    demandeur = serializers.CharField(source="demande.demandeur.nom_affiche")

    class Meta:
        model = RendezVous
        fields = ["id", "creneau", "reference_demande", "libelle_demande", "statut", "statut_libelle",
                  "date_creation", "demandeur"]


class PriseRdvSerializer(serializers.Serializer):
    reference_demande = serializers.CharField()
    creneau = serializers.IntegerField()


class GenerationCreneauxSerializer(serializers.Serializer):
    date = serializers.DateField()
    heure_debut = serializers.TimeField()
    heure_fin = serializers.TimeField()
    duree_minutes = serializers.IntegerField(min_value=10, max_value=240, default=30)
    capacite = serializers.IntegerField(min_value=1, max_value=100, default=5)
    centre = serializers.CharField(max_length=100, required=False, allow_blank=True)


@api_view(["GET"])
@permission_classes([EstAgentOuCitoyen])
def creneaux(request):
    """Citoyen : créneaux disponibles. Agent : tous les créneaux de la période."""
    debut = request.query_params.get("du")
    fin = request.query_params.get("au")
    from datetime import date
    debut = date.fromisoformat(debut) if debut else timezone.localdate()
    fin = date.fromisoformat(fin) if fin else debut + timedelta(days=30)
    if request.user.est_agent:
        qs = Creneau.objects.filter(date__gte=debut, date__lte=fin).prefetch_related("rendezvous")
        return Response(CreneauSerializer(qs, many=True).data)
    return Response(CreneauSerializer(services.creneaux_disponibles(debut, fin), many=True).data)


@api_view(["POST"])
@permission_classes([EstAgent])
def generer_creneaux(request):
    from django.conf import settings
    s = GenerationCreneauxSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    d = s.validated_data
    crees = services.creer_creneaux(request.user, d["date"], d["heure_debut"], d["heure_fin"], d["duree_minutes"],
                                    d["capacite"], d.get("centre") or settings.ETATCIVIL["CENTRE_PAR_DEFAUT"])
    return Response(CreneauSerializer(crees, many=True).data, status=status.HTTP_201_CREATED)


@api_view(["GET", "POST"])
@permission_classes([EstAgentOuCitoyen])
def rendez_vous(request):
    if request.method == "POST":
        if not request.user.est_citoyen:
            return Response({"type": "regle_metier", "titre": "Accès refusé",
                             "detail": "Seul le citoyen prend rendez-vous.", "marche_a_suivre": "", "regle": ""}, status=403)
        s = PriseRdvSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        demande = get_object_or_404(Demande, reference=s.validated_data["reference_demande"], demandeur=request.user)
        creneau = get_object_or_404(Creneau, pk=s.validated_data["creneau"])
        rdv = services.prendre_rendez_vous(request.user, demande, creneau)
        return Response(RendezVousSerializer(rdv).data, status=status.HTTP_201_CREATED)

    qs = RendezVous.objects.select_related("creneau", "demande", "demande__demandeur")
    if request.user.est_citoyen:
        qs = qs.filter(demande__demandeur=request.user)
    else:
        jour = request.query_params.get("date")
        if jour:
            qs = qs.filter(creneau__date=jour)
    statut = request.query_params.get("statut")
    if statut in StatutRdv.values:
        qs = qs.filter(statut=statut)
    return Response(RendezVousSerializer(qs, many=True).data)


@api_view(["POST"])
@permission_classes([EstAgentOuCitoyen])
def annuler(request, pk):
    rdv = get_object_or_404(RendezVous, pk=pk)
    if request.user.est_citoyen and rdv.demande.demandeur_id != request.user.pk:
        return Response(status=404)
    return Response(RendezVousSerializer(services.annuler_rendez_vous(request.user, rdv)).data)


@api_view(["POST"])
@permission_classes([EstAgent])
def statut(request, pk):
    rdv = get_object_or_404(RendezVous, pk=pk)
    return Response(RendezVousSerializer(services.changer_statut_rdv(request.user, rdv, request.data.get("statut", ""))).data)
