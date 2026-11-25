"""Registre d'état civil : personnes, mariages, demandes et actes."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


# ---------------------------------------------------------------------------
# Énumérations
# ---------------------------------------------------------------------------
class Sexe(models.TextChoices):
    MASCULIN = "M", "Masculin"
    FEMININ = "F", "Féminin"


class RegimeMatrimonial(models.TextChoices):
    MONOGAMIE = "MONOGAMIE", "Monogamie"
    POLYGAMIE = "POLYGAMIE", "Polygamie"


class EtatMariage(models.TextChoices):
    EN_COURS = "EN_COURS", "En cours"
    DISSOUS_DECES = "DISSOUS_DECES", "Dissous par décès"
    DISSOUS_DIVORCE = "DISSOUS_DIVORCE", "Dissous par divorce"


class SituationMatrimoniale(models.TextChoices):
    CELIBATAIRE = "CELIBATAIRE", "Célibataire"
    MARIE = "MARIE", "Marié(e)"
    DIVORCE = "DIVORCE", "Divorcé(e)"
    VEUF = "VEUF", "Veuf / veuve"


class TypeActe(models.TextChoices):
    NAISSANCE = "NAISSANCE", "Naissance"
    MARIAGE = "MARIAGE", "Mariage"


class StatutDemande(models.TextChoices):
    ENREGISTREE = "ENREGISTREE", "Enregistrée"
    FORMALITES_A_FAIRE = "FORMALITES_A_FAIRE", "Formalités à faire"
    EN_VERIFICATION = "EN_VERIFICATION", "En vérification"
    VALIDEE = "VALIDEE", "Validée"
    ACTE_DISPONIBLE = "ACTE_DISPONIBLE", "Acte disponible"
    REJETEE = "REJETEE", "Rejetée"


# Transitions autorisées entre statuts (le passage à ACTE_DISPONIBLE se fait
# uniquement par l'établissement de l'acte, voir services.rendre_acte_disponible).
TRANSITIONS_STATUT = {
    StatutDemande.ENREGISTREE: {StatutDemande.FORMALITES_A_FAIRE, StatutDemande.EN_VERIFICATION, StatutDemande.REJETEE},
    StatutDemande.FORMALITES_A_FAIRE: {StatutDemande.EN_VERIFICATION, StatutDemande.REJETEE},
    StatutDemande.EN_VERIFICATION: {StatutDemande.FORMALITES_A_FAIRE, StatutDemande.VALIDEE, StatutDemande.REJETEE},
    StatutDemande.VALIDEE: set(),
    StatutDemande.ACTE_DISPONIBLE: set(),
    StatutDemande.REJETEE: set(),
}


# ---------------------------------------------------------------------------
# Personne
# ---------------------------------------------------------------------------
class Personne(models.Model):
    """Identité civile. Distincte du compte : un nouveau-né n'a pas de compte ni de CNI."""

    numero_cni = models.CharField("numéro de CNI", max_length=20, unique=True, null=True, blank=True)
    nom = models.CharField(max_length=60)
    prenoms = models.CharField("prénoms", max_length=100)
    sexe = models.CharField(max_length=1, choices=Sexe.choices)
    date_naissance = models.DateField("date de naissance")
    heure_naissance = models.TimeField("heure de naissance", null=True, blank=True)
    lieu_naissance = models.CharField("lieu de naissance", max_length=100)
    nationalite = models.CharField("nationalité", max_length=50, default="Camerounaise")
    profession = models.CharField(max_length=80, blank=True)
    adresse = models.CharField("domicile", max_length=150, blank=True)
    pere = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="enfants_pere")
    mere = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="enfants_mere")
    est_decede = models.BooleanField("décédé(e)", default=False)
    date_deces = models.DateField("date de décès", null=True, blank=True)

    class Meta:
        ordering = ["nom", "prenoms"]

    def __str__(self) -> str:
        return f"{self.nom} {self.prenoms}"

    @property
    def nom_complet(self) -> str:
        return f"{self.prenoms} {self.nom}"

    def clean(self):
        if self.date_naissance and self.date_naissance > timezone.localdate():
            raise ValidationError({"date_naissance": "La date de naissance ne peut pas être dans le futur."})
        if self.numero_cni == "":
            self.numero_cni = None

    def save(self, *args, **kwargs):
        if self.numero_cni == "":
            self.numero_cni = None
        super().save(*args, **kwargs)

    # --- filiation ---------------------------------------------------------
    @property
    def enfants(self):
        return Personne.objects.filter(models.Q(pere=self) | models.Q(mere=self))

    def est_parent_de(self, autre: "Personne") -> bool:
        return autre.pere_id == self.pk or autre.mere_id == self.pk

    # --- mariages ----------------------------------------------------------
    def mariages(self):
        return Mariage.objects.filter(models.Q(epoux=self) | models.Q(epouse=self))

    def mariages_en_cours(self):
        return self.mariages().filter(etat=EtatMariage.EN_COURS)

    @property
    def nb_mariages_en_cours(self) -> int:
        """Donnée calculée du dictionnaire de données."""
        return self.mariages_en_cours().count()

    @property
    def situation_matrimoniale(self) -> str:
        """Attribut dérivé `/situationMatrimoniale` (BF7) : jamais stocké."""
        if self.mariages_en_cours().exists():
            return SituationMatrimoniale.MARIE
        dernier = self.mariages().exclude(date_dissolution=None).order_by("-date_dissolution").first()
        if dernier is None:
            return SituationMatrimoniale.CELIBATAIRE
        if dernier.etat == EtatMariage.DISSOUS_DECES:
            return SituationMatrimoniale.VEUF
        return SituationMatrimoniale.DIVORCE

    def get_situation_matrimoniale_display(self) -> str:
        return SituationMatrimoniale(self.situation_matrimoniale).label


# ---------------------------------------------------------------------------
# Mariage
# ---------------------------------------------------------------------------
class Mariage(models.Model):
    """Union de deux personnes. Jamais supprimé, seul son état change (RG8)."""

    numero_mariage = models.CharField(max_length=20, unique=True)
    epoux = models.ForeignKey(Personne, on_delete=models.PROTECT, related_name="mariages_epoux")
    epouse = models.ForeignKey(Personne, on_delete=models.PROTECT, related_name="mariages_epouse")
    regime = models.CharField(max_length=10, choices=RegimeMatrimonial.choices)
    date_celebration = models.DateField("date de célébration")
    lieu_celebration = models.CharField(max_length=100)
    etat = models.CharField(max_length=16, choices=EtatMariage.choices, default=EtatMariage.EN_COURS)
    date_dissolution = models.DateField(null=True, blank=True)
    reference_justificatif = models.CharField(
        "référence du justificatif", max_length=60, blank=True,
        help_text="Référence de l'acte de décès ou du jugement de divorce présenté au guichet.",
    )
    dissolution_enregistree_par = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-date_celebration"]

    def __str__(self) -> str:
        return f"Mariage {self.numero_mariage}"

    def delete(self, *args, **kwargs):
        raise ValidationError("RG8 : un mariage n'est jamais supprimé, seul son état change.")

    def conjoint_de(self, personne: Personne) -> Personne:
        return self.epouse if personne.pk == self.epoux_id else self.epoux


# ---------------------------------------------------------------------------
# Demandes
# ---------------------------------------------------------------------------
class Demande(models.Model):
    """Classe abstraite du diagramme, réalisée par héritage multi-tables."""

    reference = models.CharField(max_length=20, unique=True, editable=False)
    type_acte = models.CharField(max_length=10, choices=TypeActe.choices)
    demandeur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="demandes")
    date_depot = models.DateTimeField(default=timezone.now)
    statut = models.CharField(max_length=20, choices=StatutDemande.choices, default=StatutDemande.ENREGISTREE)
    agent_traitant = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="demandes_traitees"
    )
    motif_rejet = models.TextField(blank=True)
    commentaire = models.TextField("autres informations", blank=True)

    class Meta:
        ordering = ["-date_depot"]

    def __str__(self) -> str:
        return self.reference

    def concrete(self):
        """Renvoie l'objet DemandeNaissance ou DemandeMariage correspondant."""
        if self.type_acte == TypeActe.NAISSANCE:
            return self.demandenaissance
        return self.demandemariage

    def personnes_concernees(self):
        d = self.concrete()
        if isinstance(d, DemandeNaissance):
            return [p for p in (d.enfant, d.enfant.pere, d.enfant.mere) if p]
        return [d.epoux, d.epouse]

    @property
    def libelle(self) -> str:
        d = self.concrete()
        if isinstance(d, DemandeNaissance):
            return f"Naissance de {d.enfant.nom_complet}"
        return f"Mariage {d.epoux.nom_complet} et {d.epouse.nom_complet}"


class DemandeNaissance(Demande):
    enfant = models.ForeignKey(Personne, on_delete=models.PROTECT, related_name="demandes_naissance")
    centre_etat_civil = models.CharField("centre d'état civil", max_length=100)
    declarant_lien = models.CharField(
        "lien du déclarant avec l'enfant", max_length=10,
        choices=[("PERE", "Père"), ("MERE", "Mère"), ("AUTRE", "Autre")], default="PERE",
    )


class DemandeMariage(Demande):
    epoux = models.ForeignKey(Personne, on_delete=models.PROTECT, related_name="demandes_mariage_epoux")
    epouse = models.ForeignKey(Personne, on_delete=models.PROTECT, related_name="demandes_mariage_epouse")
    regime = models.CharField(max_length=10, choices=RegimeMatrimonial.choices)
    date_celebration_prevue = models.DateField()
    lieu_celebration = models.CharField(max_length=100)
    mariage = models.OneToOneField(Mariage, on_delete=models.PROTECT, null=True, blank=True, related_name="demande")


class HistoriqueStatut(models.Model):
    """Historique des statuts (besoin non fonctionnel « Intégrité »)."""

    demande = models.ForeignKey(Demande, on_delete=models.CASCADE, related_name="historique")
    ancien_statut = models.CharField(max_length=20, choices=StatutDemande.choices, blank=True)
    nouveau_statut = models.CharField(max_length=20, choices=StatutDemande.choices)
    date = models.DateTimeField(default=timezone.now)
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    commentaire = models.TextField(blank=True)

    class Meta:
        ordering = ["date", "pk"]


# ---------------------------------------------------------------------------
# Actes
# ---------------------------------------------------------------------------
class Acte(models.Model):
    numero_acte = models.CharField(max_length=20, unique=True)
    type_acte = models.CharField(max_length=10, choices=TypeActe.choices)
    demande = models.OneToOneField(Demande, on_delete=models.PROTECT, related_name="acte")
    date_etablissement = models.DateField(default=timezone.localdate)
    fichier_pdf = models.FileField(upload_to="actes/%Y/", blank=True)
    est_disponible = models.BooleanField(default=False)
    etabli_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-date_etablissement"]

    def __str__(self) -> str:
        return f"Acte {self.numero_acte}"

    @property
    def libelle(self) -> str:
        return self.demande.libelle.replace("Naissance de", "Acte de naissance de").replace(
            "Mariage ", "Acte de mariage de ", 1
        )


# ---------------------------------------------------------------------------
# Justificatifs de décès et de divorce (BF8)
# ---------------------------------------------------------------------------
class TypeJustificatif(models.TextChoices):
    DECES = "DECES", "Décès"
    DIVORCE = "DIVORCE", "Divorce"


class StatutJustificatif(models.TextChoices):
    EN_ATTENTE = "EN_ATTENTE", "En attente"
    VALIDE = "VALIDE", "Validé"
    REJETE = "REJETE", "Rejeté"


def chemin_justificatif(instance, nom_fichier: str) -> str:
    """Nom aléatoire : le nom d'origine n'apparaît pas dans le stockage (stockage protégé)."""
    import uuid
    from pathlib import Path
    return f"justificatifs/{timezone.localdate():%Y}/{uuid.uuid4().hex}{Path(nom_fichier).suffix.lower()}"


class Justificatif(models.Model):
    """Acte de décès ou jugement de divorce scanné, déposé par un citoyen et traité par un agent autorisé (RG11)."""

    mariage = models.ForeignKey(Mariage, on_delete=models.PROTECT, related_name="justificatifs")
    type_justificatif = models.CharField(max_length=7, choices=TypeJustificatif.choices)
    defunt = models.ForeignKey(Personne, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
                               help_text="Conjoint décédé (justificatif de décès seulement).")
    date_evenement = models.DateField("date du décès ou du jugement")
    reference_document = models.CharField("référence du document", max_length=60)
    fichier = models.FileField(upload_to=chemin_justificatif)
    nom_fichier = models.CharField("nom du fichier d'origine", max_length=150)
    deposant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="justificatifs")
    date_depot = models.DateTimeField(default=timezone.now)
    statut = models.CharField(max_length=10, choices=StatutJustificatif.choices, default=StatutJustificatif.EN_ATTENTE)
    motif_rejet = models.TextField(blank=True)
    agent_traitant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
                                       related_name="justificatifs_traites")
    date_traitement = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-date_depot"]

    def __str__(self) -> str:
        return f"Justificatif de {self.get_type_justificatif_display().lower()} – {self.mariage}"


class Compteur(models.Model):
    """Compteurs annuels servant à générer les références uniques."""

    cle = models.CharField(max_length=20, unique=True)
    valeur = models.PositiveIntegerField(default=0)
