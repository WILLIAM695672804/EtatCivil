from django.utils import timezone
from rest_framework import serializers

from .models import (
    Acte, Demande, DemandeMariage, DemandeNaissance, HistoriqueStatut, Mariage, Personne,
    RegimeMatrimonial, Sexe, StatutDemande,
)


def _valider_cni(v):
    if v in (None, ""):
        return None
    v = v.strip().replace(" ", "")
    if not v.isdigit() or not 9 <= len(v) <= 17:
        raise serializers.ValidationError("Le numéro de CNI comporte de 9 à 17 chiffres.")
    return v


class PersonneSaisieSerializer(serializers.Serializer):
    """Saisie d'une personne dans un formulaire (parent, futur époux)."""

    id = serializers.IntegerField(required=False)
    numero_cni = serializers.CharField(max_length=20, required=False, allow_blank=True, allow_null=True)
    nom = serializers.CharField(max_length=60)
    prenoms = serializers.CharField(max_length=100)
    sexe = serializers.ChoiceField(choices=Sexe.choices)
    date_naissance = serializers.DateField()
    lieu_naissance = serializers.CharField(max_length=100)
    nationalite = serializers.CharField(max_length=50, required=False, allow_blank=True)
    profession = serializers.CharField(max_length=80, required=False, allow_blank=True)
    adresse = serializers.CharField(max_length=150, required=False, allow_blank=True)

    validate_numero_cni = staticmethod(_valider_cni)

    def validate_date_naissance(self, v):
        if v > timezone.localdate():
            raise serializers.ValidationError("La date de naissance ne peut pas être dans le futur.")
        return v


class EnfantSaisieSerializer(serializers.Serializer):
    nom = serializers.CharField(max_length=60)
    prenoms = serializers.CharField(max_length=100)
    sexe = serializers.ChoiceField(choices=Sexe.choices)
    date_naissance = serializers.DateField()
    heure_naissance = serializers.TimeField(required=False, allow_null=True)
    lieu_naissance = serializers.CharField(max_length=100)
    nationalite = serializers.CharField(max_length=50, required=False, allow_blank=True)

    def validate_date_naissance(self, v):
        if v > timezone.localdate():
            raise serializers.ValidationError("La date de naissance ne peut pas être dans le futur.")
        return v


class DemandeNaissanceSaisieSerializer(serializers.Serializer):
    enfant = EnfantSaisieSerializer()
    pere = PersonneSaisieSerializer(required=False, allow_null=True)
    mere = PersonneSaisieSerializer(required=False, allow_null=True)
    declarant_lien = serializers.ChoiceField(choices=[("PERE", "Père"), ("MERE", "Mère"), ("AUTRE", "Autre")])
    centre_etat_civil = serializers.CharField(max_length=100, required=False, allow_blank=True)
    commentaire = serializers.CharField(required=False, allow_blank=True)


class DemandeMariageSaisieSerializer(serializers.Serializer):
    epoux = PersonneSaisieSerializer()
    epouse = PersonneSaisieSerializer()
    regime = serializers.ChoiceField(choices=RegimeMatrimonial.choices)
    date_celebration_prevue = serializers.DateField()
    lieu_celebration = serializers.CharField(max_length=100, required=False, allow_blank=True)
    commentaire = serializers.CharField(required=False, allow_blank=True)


# --- Lecture -----------------------------------------------------------------
class PersonneSerializer(serializers.ModelSerializer):
    sexe_libelle = serializers.CharField(source="get_sexe_display", read_only=True)

    class Meta:
        model = Personne
        fields = ["id", "numero_cni", "nom", "prenoms", "sexe", "sexe_libelle", "date_naissance",
                  "heure_naissance", "lieu_naissance", "nationalite", "profession", "adresse", "est_decede"]


class HistoriqueSerializer(serializers.ModelSerializer):
    statut_libelle = serializers.CharField(source="get_nouveau_statut_display")
    auteur = serializers.CharField(source="auteur.username")

    class Meta:
        model = HistoriqueStatut
        fields = ["nouveau_statut", "statut_libelle", "date", "auteur", "commentaire"]


class DemandeListeSerializer(serializers.ModelSerializer):
    statut_libelle = serializers.CharField(source="get_statut_display")
    type_libelle = serializers.CharField(source="get_type_acte_display")
    libelle = serializers.CharField()
    demandeur = serializers.CharField(source="demandeur.username")

    class Meta:
        model = Demande
        fields = ["reference", "type_acte", "type_libelle", "libelle", "statut", "statut_libelle",
                  "date_depot", "demandeur"]


class DemandeDetailSerializer(DemandeListeSerializer):
    historique = HistoriqueSerializer(many=True)
    details = serializers.SerializerMethodField()
    acte = serializers.SerializerMethodField()
    rendez_vous = serializers.SerializerMethodField()
    transitions = serializers.SerializerMethodField()

    class Meta(DemandeListeSerializer.Meta):
        fields = DemandeListeSerializer.Meta.fields + [
            "motif_rejet", "commentaire", "historique", "details", "acte", "rendez_vous", "transitions"]

    def get_details(self, obj):
        d = obj.concrete()
        if isinstance(d, DemandeNaissance):
            e = d.enfant
            return {
                "enfant": PersonneSerializer(e).data,
                "pere": PersonneSerializer(e.pere).data if e.pere else None,
                "mere": PersonneSerializer(e.mere).data if e.mere else None,
                "declarant_lien": d.get_declarant_lien_display(),
                "centre_etat_civil": d.centre_etat_civil,
            }
        return {
            "epoux": PersonneSerializer(d.epoux).data,
            "epouse": PersonneSerializer(d.epouse).data,
            "regime": d.get_regime_display(),
            "date_celebration_prevue": d.date_celebration_prevue.strftime("%d/%m/%Y"),
            "lieu_celebration": d.lieu_celebration,
            "numero_mariage": d.mariage.numero_mariage if d.mariage else None,
        }

    def get_acte(self, obj):
        acte = getattr(obj, "acte", None)
        if acte and acte.est_disponible:
            return {"numero_acte": acte.numero_acte, "pdf": f"/api/actes/{acte.numero_acte}/pdf/"}
        return None

    def get_rendez_vous(self, obj):
        return [{"id": r.id, "date": r.creneau.date.strftime("%d/%m/%Y"), "heure": r.creneau.heure_debut.strftime("%H:%M"),
                 "centre": r.creneau.centre, "statut": r.statut, "statut_libelle": r.get_statut_display()}
                for r in obj.rendezvous.select_related("creneau")]

    def get_transitions(self, obj):
        from .models import TRANSITIONS_STATUT
        return [{"code": s, "libelle": StatutDemande(s).label}
                for s in sorted(TRANSITIONS_STATUT.get(obj.statut, set()))]


class ChangementStatutSerializer(serializers.Serializer):
    statut = serializers.ChoiceField(choices=StatutDemande.choices)
    commentaire = serializers.CharField(required=False, allow_blank=True, default="")
    date_celebration_effective = serializers.DateField(required=False, allow_null=True)


class ActeSerializer(serializers.ModelSerializer):
    type_libelle = serializers.CharField(source="get_type_acte_display")
    libelle = serializers.CharField()
    reference_demande = serializers.CharField(source="demande.reference")
    pdf = serializers.SerializerMethodField()
    concerne_enfant = serializers.SerializerMethodField()

    class Meta:
        model = Acte
        fields = ["numero_acte", "type_acte", "type_libelle", "libelle", "date_etablissement",
                  "reference_demande", "pdf", "concerne_enfant"]

    def get_pdf(self, obj):
        return f"/api/actes/{obj.numero_acte}/pdf/"

    def get_concerne_enfant(self, obj):
        user = self.context.get("request").user if self.context.get("request") else None
        if not user or not user.personne_id or obj.type_acte != "NAISSANCE":
            return False
        return obj.demande.demandenaissance.enfant_id != user.personne_id


class MariageSerializer(serializers.ModelSerializer):
    epoux = PersonneSerializer()
    epouse = PersonneSerializer()
    etat_libelle = serializers.CharField(source="get_etat_display")
    regime_libelle = serializers.CharField(source="get_regime_display")

    class Meta:
        model = Mariage
        fields = ["id", "numero_mariage", "epoux", "epouse", "regime", "regime_libelle", "date_celebration",
                  "lieu_celebration", "etat", "etat_libelle", "date_dissolution", "reference_justificatif"]
