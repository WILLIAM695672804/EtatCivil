"""API des justificatifs de décès et de divorce (BF8, RG9 à RG11)."""
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from apps.comptes.exceptions import RegleMetierErreur
from apps.comptes.models import CodePermission
from apps.comptes.permissions import EstAgentOuCitoyen

from . import services_justificatifs as services
from .models import Justificatif, Mariage, StatutJustificatif, TypeJustificatif
from .serializers import MariageSerializer


class JustificatifSerializer(serializers.ModelSerializer):
    type_libelle = serializers.CharField(source="get_type_justificatif_display")
    statut_libelle = serializers.CharField(source="get_statut_display")
    mariage = MariageSerializer()
    defunt = serializers.SerializerMethodField()
    deposant = serializers.CharField(source="deposant.username")
    deposant_nom = serializers.CharField(source="deposant.nom_affiche")
    agent_traitant = serializers.CharField(source="agent_traitant.username", default=None)
    fichier = serializers.SerializerMethodField()

    class Meta:
        model = Justificatif
        fields = ["id", "type_justificatif", "type_libelle", "statut", "statut_libelle", "mariage", "defunt",
                  "date_evenement", "reference_document", "nom_fichier", "fichier", "deposant", "deposant_nom",
                  "date_depot", "motif_rejet", "agent_traitant", "date_traitement"]

    def get_defunt(self, obj):
        return {"id": obj.defunt_id, "nom": obj.defunt.nom_complet} if obj.defunt_id else None

    def get_fichier(self, obj):
        return f"/api/justificatifs/{obj.pk}/fichier/"


class DepotSerializer(serializers.Serializer):
    mariage = serializers.IntegerField()
    type_justificatif = serializers.ChoiceField(choices=TypeJustificatif.choices)
    date_evenement = serializers.DateField()
    reference_document = serializers.CharField(max_length=60)
    fichier = serializers.FileField(allow_empty_file=False)


class RejetSerializer(serializers.Serializer):
    motif = serializers.CharField(allow_blank=True, default="")


@api_view(["GET", "POST"])
@permission_classes([EstAgentOuCitoyen])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def justificatifs(request):
    if request.method == "POST":
        s = DepotSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        mariage = get_object_or_404(Mariage, pk=d["mariage"])
        j = services.deposer_justificatif(request.user, mariage, d["type_justificatif"], d["date_evenement"],
                                          d["reference_document"], d["fichier"])
        return Response(JustificatifSerializer(j).data, status=status.HTTP_201_CREATED)
    if request.user.est_agent and not request.user.a_permission(CodePermission.VALIDER_JUSTIFICATIF):
        raise RegleMetierErreur("Accès refusé", "Vous n'avez pas la permission de traiter les justificatifs.",
                                "Demandez-la au super administrateur.", "RG11", code_http=403)
    qs = services.justificatifs_visibles(request.user)
    statut = request.query_params.get("statut")
    if statut in StatutJustificatif.values:
        qs = qs.filter(statut=statut)
    if request.user.est_agent:
        qs = qs.order_by("date_depot")  # le plus ancien d'abord : file d'attente
    return Response(JustificatifSerializer(qs, many=True).data)


def _justificatif(request, pk) -> Justificatif:
    j = get_object_or_404(services.justificatifs_visibles(request.user), pk=pk)
    return j


@api_view(["GET"])
@permission_classes([EstAgentOuCitoyen])
def justificatif_detail(request, pk):
    return Response(JustificatifSerializer(_justificatif(request, pk)).data)


@api_view(["GET"])
@permission_classes([EstAgentOuCitoyen])
def justificatif_fichier(request, pk):
    """Stockage protégé : le fichier n'est jamais servi directement, seulement après contrôle d'accès."""
    j = _justificatif(request, pk)
    types = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
    extension = "." + j.fichier.name.rsplit(".", 1)[-1].lower()
    reponse = FileResponse(j.fichier.open("rb"), content_type=types.get(extension, "application/octet-stream"),
                           filename=j.nom_fichier)
    reponse["X-Content-Type-Options"] = "nosniff"
    reponse["Cache-Control"] = "private, no-store"
    return reponse


@api_view(["POST"])
@permission_classes([EstAgentOuCitoyen])
def justificatif_valider(request, pk):
    return Response(JustificatifSerializer(services.valider_justificatif(request.user, _justificatif(request, pk))).data)


@api_view(["POST"])
@permission_classes([EstAgentOuCitoyen])
def justificatif_rejeter(request, pk):
    s = RejetSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    j = services.rejeter_justificatif(request.user, _justificatif(request, pk), s.validated_data["motif"])
    return Response(JustificatifSerializer(j).data)
