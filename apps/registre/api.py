"""API du registre : demandes (BF2, BF3, BF5), actes (BF6), situation matrimoniale, dissolutions."""
from django.db.models import Count, Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.comptes.exceptions import RegleMetierErreur
from apps.comptes.permissions import EstAgent, EstAgentOuCitoyen, EstCitoyen
from apps.rendezvous.models import Creneau, RendezVous, STATUTS_ACTIFS

from . import services
from .models import Acte, Demande, Justificatif, StatutDemande, StatutJustificatif
from .serializers import (
    ActeSerializer, ChangementStatutSerializer, DemandeDetailSerializer, DemandeListeSerializer,
    DemandeMariageSaisieSerializer, DemandeNaissanceSaisieSerializer, MariageSerializer,
)


def _paginer(request, qs, serializer_cls, **kw):
    from rest_framework.pagination import PageNumberPagination
    p = PageNumberPagination()
    page = p.paginate_queryset(qs, request)
    return p.get_paginated_response(serializer_cls(page, many=True, context={"request": request}, **kw).data)


# --- Demandes -----------------------------------------------------------------
@api_view(["GET"])
@permission_classes([EstAgentOuCitoyen])
def demandes(request):
    qs = services.demandes_visibles(request.user).select_related("demandeur")
    q = request.query_params.get("q", "").strip()
    if q:
        qs = qs.filter(reference__icontains=q)
    statut = request.query_params.get("statut")
    if statut in StatutDemande.values:
        qs = qs.filter(statut=statut)
    type_acte = request.query_params.get("type")
    if type_acte in ("NAISSANCE", "MARIAGE"):
        qs = qs.filter(type_acte=type_acte)
    tri = request.query_params.get("tri", "-date_depot")
    if tri.lstrip("-") in {"date_depot", "reference", "statut"}:
        qs = qs.order_by(tri)
    return _paginer(request, qs, DemandeListeSerializer)


@api_view(["POST"])
@permission_classes([EstCitoyen])
def demande_naissance(request):
    s = DemandeNaissanceSaisieSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    d = services.creer_demande_naissance(request.user, s.validated_data)
    return Response(DemandeDetailSerializer(d.demande_ptr).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([EstCitoyen])
def demande_mariage(request):
    s = DemandeMariageSaisieSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    d = services.creer_demande_mariage(request.user, s.validated_data)
    return Response(DemandeDetailSerializer(d.demande_ptr).data, status=status.HTTP_201_CREATED)


def _demande_ou_404(user, reference) -> Demande:
    return get_object_or_404(services.demandes_visibles(user), reference=reference)


@api_view(["GET"])
@permission_classes([EstAgentOuCitoyen])
def demande_detail(request, reference):
    return Response(DemandeDetailSerializer(_demande_ou_404(request.user, reference)).data)


@api_view(["POST"])
@permission_classes([EstAgent])
def demande_statut(request, reference):
    demande = _demande_ou_404(request.user, reference)
    s = ChangementStatutSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    d = services.changer_statut(request.user, demande, s.validated_data["statut"],
                                s.validated_data["commentaire"], s.validated_data.get("date_celebration_effective"))
    return Response(DemandeDetailSerializer(d).data)


@api_view(["POST"])
@permission_classes([EstAgent])
def demande_acte(request, reference):
    demande = _demande_ou_404(request.user, reference)
    acte = services.rendre_acte_disponible(request.user, demande)
    return Response(ActeSerializer(acte, context={"request": request}).data, status=status.HTTP_201_CREATED)


# --- Actes ---------------------------------------------------------------------
@api_view(["GET"])
@permission_classes([EstCitoyen])
def actes(request):
    return Response(ActeSerializer(services.actes_accessibles(request.user), many=True, context={"request": request}).data)


def _acte_autorise(user, numero) -> Acte:
    acte = get_object_or_404(Acte.objects.select_related("demande"), numero_acte=numero)
    if not services.peut_consulter_acte(user, acte):
        # Confidentialité (BF6, RG3) : on ne révèle pas l'existence de l'acte.
        raise RegleMetierErreur("Accès refusé", "Vous n'êtes pas autorisé à consulter cet acte.",
                                "Seules les personnes concernées par l'acte et les parents d'un enfant y ont accès.",
                                "RG3", code_http=403)
    return acte


@api_view(["GET"])
@permission_classes([EstAgentOuCitoyen])
def acte_detail(request, numero):
    acte = _acte_autorise(request.user, numero)
    data = ActeSerializer(acte, context={"request": request}).data
    data["details"] = DemandeDetailSerializer(acte.demande).data["details"]
    return Response(data)


@api_view(["GET"])
@permission_classes([EstAgentOuCitoyen])
def acte_pdf(request, numero):
    acte = _acte_autorise(request.user, numero)
    if not acte.fichier_pdf:
        from .pdf import generer_pdf_acte
        generer_pdf_acte(acte)
        acte.save(update_fields=["fichier_pdf"])
    telecharger = request.query_params.get("telecharger") == "1"
    return FileResponse(acte.fichier_pdf.open("rb"), content_type="application/pdf",
                        as_attachment=telecharger, filename=f"{acte.numero_acte}.pdf")


# --- Situation matrimoniale (citoyen, lecture seule) ----------------------------
@api_view(["GET"])
@permission_classes([EstCitoyen])
def situation_matrimoniale(request):
    p = request.user.personne
    mariages = p.mariages().select_related("epoux", "epouse")
    return Response({
        "situation": p.situation_matrimoniale,
        "situation_libelle": p.get_situation_matrimoniale_display(),
        "nb_mariages_en_cours": p.nb_mariages_en_cours,
        "mariages": MariageSerializer(mariages, many=True).data,  # RG8 : historique complet
    })


@api_view(["GET"])
@permission_classes([EstAgent])
def statistiques_agent(request):
    aujourd_hui = timezone.localdate()
    par_statut = dict(Demande.objects.values_list("statut").annotate(n=Count("pk")))
    return Response({
        "demandes_par_statut": {s: par_statut.get(s, 0) for s in StatutDemande.values},
        "statuts": dict(StatutDemande.choices),
        "demandes_aujourdhui": Demande.objects.filter(date_depot__date=aujourd_hui).count(),
        "rdv_aujourdhui": RendezVous.objects.filter(creneau__date=aujourd_hui, statut__in=STATUTS_ACTIFS).count(),
        "creneaux_a_venir": Creneau.objects.filter(date__gte=aujourd_hui).count(),
        "justificatifs_en_attente": Justificatif.objects.filter(statut=StatutJustificatif.EN_ATTENTE).count(),
        "permissions": list(request.user.permissions_agent.values_list("code", flat=True)),
    })
