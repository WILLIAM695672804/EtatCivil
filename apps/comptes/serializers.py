from django.utils import timezone
from rest_framework import serializers

from apps.registre.models import Sexe

from .models import CodePermission, Utilisateur

CHIFFRES_CNI = "0123456789"


class InscriptionSerializer(serializers.Serializer):
    nom = serializers.CharField(max_length=60)
    prenoms = serializers.CharField(max_length=100)
    sexe = serializers.ChoiceField(choices=Sexe.choices)
    date_naissance = serializers.DateField()
    lieu_naissance = serializers.CharField(max_length=100)
    numero_cni = serializers.CharField(max_length=20)
    nationalite = serializers.CharField(max_length=50, required=False, allow_blank=True)
    profession = serializers.CharField(max_length=80, required=False, allow_blank=True)
    adresse = serializers.CharField(max_length=150, required=False, allow_blank=True)
    telephone = serializers.CharField(max_length=20)
    email = serializers.EmailField(required=False, allow_blank=True)

    def validate_numero_cni(self, v):
        v = v.strip().replace(" ", "")
        if not v.isdigit() or not 9 <= len(v) <= 17:
            raise serializers.ValidationError("Le numéro de CNI comporte de 9 à 17 chiffres, sans espace ni lettre.")
        return v

    def validate_telephone(self, v):
        v = v.replace(" ", "")
        brut = v[4:] if v.startswith("+237") else v
        if not brut.isdigit() or len(brut) != 9 or brut[0] not in "62":
            raise serializers.ValidationError("Saisissez un numéro camerounais à 9 chiffres, par exemple 6 77 12 34 56.")
        return v

    def validate_date_naissance(self, v):
        aujourd_hui = timezone.localdate()
        if v > aujourd_hui:
            raise serializers.ValidationError("La date de naissance ne peut pas être dans le futur.")
        if (aujourd_hui - v).days < 18 * 365:
            raise serializers.ValidationError("Il faut avoir au moins 18 ans pour créer un compte. Un parent peut faire les démarches pour un enfant.")
        return v


class ConnexionSerializer(serializers.Serializer):
    identifiant = serializers.CharField()
    mot_de_passe = serializers.CharField(trim_whitespace=False)


class UtilisateurSerializer(serializers.ModelSerializer):
    identifiant = serializers.CharField(source="username")
    nom_affiche = serializers.CharField()
    permissions = serializers.SerializerMethodField()
    personne = serializers.SerializerMethodField()

    class Meta:
        model = Utilisateur
        fields = ["id", "identifiant", "nom_affiche", "role", "statut_compte", "email", "telephone",
                  "permissions", "personne", "date_creation"]

    def get_permissions(self, obj):
        return list(obj.permissions_agent.values_list("code", flat=True)) if obj.est_agent else []

    def get_personne(self, obj):
        p = obj.personne
        if p is None:
            return None
        return {
            "id": p.pk, "nom": p.nom, "prenoms": p.prenoms, "sexe": p.sexe, "numero_cni": p.numero_cni,
            "date_naissance": p.date_naissance.strftime("%d/%m/%Y"), "lieu_naissance": p.lieu_naissance,
            "nationalite": p.nationalite, "profession": p.profession, "adresse": p.adresse,
        }


class ProfilSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_blank=True)
    telephone = serializers.CharField(max_length=20, required=False)
    profession = serializers.CharField(max_length=80, required=False, allow_blank=True)
    adresse = serializers.CharField(max_length=150, required=False, allow_blank=True)

    validate_telephone = InscriptionSerializer.validate_telephone


class AgentCreationSerializer(serializers.Serializer):
    nom = serializers.CharField(max_length=60)
    prenoms = serializers.CharField(max_length=100)
    email = serializers.EmailField(required=False, allow_blank=True)
    telephone = serializers.CharField(max_length=20, required=False, allow_blank=True)
    permissions = serializers.ListField(child=serializers.ChoiceField(choices=CodePermission.choices), required=False)


class PermissionsSerializer(serializers.Serializer):
    permissions = serializers.ListField(child=serializers.ChoiceField(choices=CodePermission.choices), allow_empty=True)


class StatutCompteSerializer(serializers.Serializer):
    actif = serializers.BooleanField()
