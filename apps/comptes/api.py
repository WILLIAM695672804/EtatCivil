"""API des comptes : authentification (BF1), profil, gestion des agents par le super administrateur."""
from django.contrib.auth import authenticate, login, logout
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from apps.journal.models import EntreeJournal, TypeAuteur
from apps.registre.models import Demande, StatutDemande

from . import services
from .exceptions import RegleMetierErreur
from .models import Permission, Role, StatutCompte, Utilisateur
from .permissions import EstSuperAdmin
from .serializers import (
    AgentCreationSerializer, ConnexionSerializer, InscriptionSerializer, PermissionsSerializer,
    ProfilSerializer, StatutCompteSerializer, UtilisateurSerializer,
)


class LimiteConnexion(AnonRateThrottle):
    rate = "20/min"


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LimiteConnexion])
def inscription(request):
    s = InscriptionSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    utilisateur, mot_de_passe = services.inscrire_citoyen(s.validated_data)
    return Response(
        {
            "identifiant": utilisateur.username,
            "mot_de_passe": mot_de_passe,  # affiché une seule fois (modale), jamais stocké en clair
            "email_envoye": bool(utilisateur.email),
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LimiteConnexion])
def connexion(request):
    s = ConnexionSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    identifiant = s.validated_data["identifiant"].strip().upper()
    existant = Utilisateur.objects.filter(username__iexact=identifiant).first()
    if existant and existant.statut_compte == StatutCompte.DESACTIVE:
        raise RegleMetierErreur("Compte désactivé", "Ce compte est désactivé.",
                                "Contactez le service d'état civil.", code_http=403)
    utilisateur = authenticate(request, username=existant.username if existant else identifiant,
                               password=s.validated_data["mot_de_passe"])
    if utilisateur is None:
        return Response({"type": "saisie", "champs": {"mot_de_passe": ["Identifiant ou mot de passe incorrect."]}},
                        status=status.HTTP_400_BAD_REQUEST)
    login(request, utilisateur)
    jeton, _ = Token.objects.get_or_create(user=utilisateur)
    return Response({"utilisateur": UtilisateurSerializer(utilisateur).data, "jeton": jeton.key})


@api_view(["POST"])
@permission_classes([AllowAny])
def deconnexion(request):
    if request.user.is_authenticated:
        Token.objects.filter(user=request.user).delete()
    logout(request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf(request):
    return Response({"ok": True})


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def moi(request):
    u = request.user
    if request.method == "PATCH":
        s = ProfilSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        for champ in ("email", "telephone"):
            if champ in d:
                setattr(u, champ, d[champ])
        u.save()
        if u.personne_id:
            for champ in ("profession", "adresse"):
                if champ in d:
                    setattr(u.personne, champ, d[champ])
            u.personne.save()
    return Response(UtilisateurSerializer(u).data)


# ---------------------------------------------------------------------------
# Super administrateur
# ---------------------------------------------------------------------------
@api_view(["GET", "POST"])
@permission_classes([EstSuperAdmin])
def agents(request):
    if request.method == "POST":
        s = AgentCreationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        agent, mdp = services.creer_agent(request.user, s.validated_data, s.validated_data.get("permissions", []))
        return Response({"agent": UtilisateurSerializer(agent).data, "mot_de_passe": mdp}, status=status.HTTP_201_CREATED)
    qs = Utilisateur.objects.filter(role=Role.AGENT).prefetch_related("permissions_agent")
    q = request.query_params.get("q", "").strip()
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(last_name__icontains=q) | Q(first_name__icontains=q))
    statut = request.query_params.get("statut")
    if statut in StatutCompte.values:
        qs = qs.filter(statut_compte=statut)
    return Response(UtilisateurSerializer(qs, many=True).data)


@api_view(["POST"])
@permission_classes([EstSuperAdmin])
def agent_statut(request, pk):
    agent = get_object_or_404(Utilisateur, pk=pk, role=Role.AGENT)
    s = StatutCompteSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    services.changer_statut_agent(request.user, agent, s.validated_data["actif"])
    return Response(UtilisateurSerializer(agent).data)


@api_view(["PUT"])
@permission_classes([EstSuperAdmin])
def agent_permissions(request, pk):
    agent = get_object_or_404(Utilisateur, pk=pk, role=Role.AGENT)
    s = PermissionsSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    services.definir_permissions(request.user, agent, s.validated_data["permissions"])
    return Response(UtilisateurSerializer(agent).data)


@api_view(["POST"])
@permission_classes([EstSuperAdmin])
def agent_reinitialiser(request, pk):
    agent = get_object_or_404(Utilisateur, pk=pk, role=Role.AGENT)
    return Response({"identifiant": agent.username, "mot_de_passe": services.reinitialiser_mot_de_passe(request.user, agent)})


@api_view(["GET"])
@permission_classes([EstSuperAdmin])
def permissions_disponibles(request):
    return Response([{"code": p.code, "libelle": p.libelle} for p in Permission.objects.all()])


@api_view(["GET"])
@permission_classes([EstSuperAdmin])
def statistiques_admin(request):
    agents_qs = Utilisateur.objects.filter(role=Role.AGENT)
    aujourd_hui = timezone.localdate()
    return Response({
        "agents_actifs": agents_qs.filter(statut_compte=StatutCompte.ACTIF).count(),
        "agents_desactives": agents_qs.filter(statut_compte=StatutCompte.DESACTIVE).count(),
        "citoyens": Utilisateur.objects.filter(role=Role.CITOYEN).count(),
        "actions_agents_aujourdhui": EntreeJournal.objects.filter(
            type_auteur=TypeAuteur.AGENT, horodatage__date=aujourd_hui).count(),
        "demandes_par_statut": dict(Demande.objects.values_list("statut").annotate(n=Count("pk"))),
        "statuts": dict(StatutDemande.choices),
    })
