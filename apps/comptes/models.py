"""Comptes utilisateurs et permissions.

Le diagramme de classes a une classe abstraite `Utilisateur` et trois classes
filles (Citoyen, AgentEtatCivil, SuperAdministrateur). On l'implémente par une
seule table avec un champ `role` (héritage « table unique »), ce qui est le
choix habituel avec Django : une seule table d'authentification.
"""
from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class Role(models.TextChoices):
    CITOYEN = "CITOYEN", "Citoyen"
    AGENT = "AGENT", "Agent d'état civil"
    SUPER_ADMIN = "SUPER_ADMIN", "Super administrateur"


class StatutCompte(models.TextChoices):
    ACTIF = "ACTIF", "Actif"
    DESACTIVE = "DESACTIVE", "Désactivé"


class CodePermission(models.TextChoices):
    """Permissions attribuables à un agent par le super administrateur (RG11)."""

    TRAITER_DEMANDES = "TRAITER_DEMANDES", "Traiter les demandes (changer le statut)"
    RENDRE_ACTE_DISPONIBLE = "RENDRE_ACTE_DISPONIBLE", "Établir l'acte et le rendre disponible"
    GERER_RENDEZVOUS = "GERER_RENDEZVOUS", "Gérer les rendez-vous et les disponibilités"
    VALIDER_JUSTIFICATIF = "VALIDER_JUSTIFICATIF", "Valider les justificatifs de décès et de divorce"


class Permission(models.Model):
    code = models.CharField(max_length=40, unique=True, choices=CodePermission.choices)
    libelle = models.CharField(max_length=120)

    class Meta:
        ordering = ["code"]
        verbose_name = "permission"

    def __str__(self) -> str:
        return self.libelle


class GestionnaireUtilisateurs(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra):
        extra.setdefault("role", Role.SUPER_ADMIN)
        return super().create_superuser(username, email, password, **extra)


class Utilisateur(AbstractUser):
    """Compte de connexion. `username` porte l'identifiant (CIT-48213, AGT-0007…)."""

    role = models.CharField(max_length=12, choices=Role.choices, default=Role.CITOYEN)
    statut_compte = models.CharField(max_length=10, choices=StatutCompte.choices, default=StatutCompte.ACTIF)
    telephone = models.CharField(max_length=20, blank=True)
    personne = models.OneToOneField(
        "registre.Personne",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="compte",
        help_text="Identité civile du citoyen (vide pour un agent ou un administrateur).",
    )
    permissions_agent = models.ManyToManyField(Permission, blank=True, related_name="agents")
    cree_par = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="agents_crees"
    )
    date_creation = models.DateTimeField(auto_now_add=True)

    objects = GestionnaireUtilisateurs()

    class Meta:
        verbose_name = "utilisateur"
        ordering = ["username"]

    # --- rôles -------------------------------------------------------------
    @property
    def est_citoyen(self) -> bool:
        return self.role == Role.CITOYEN

    @property
    def est_agent(self) -> bool:
        return self.role == Role.AGENT

    @property
    def est_super_admin(self) -> bool:
        return self.role == Role.SUPER_ADMIN

    @property
    def nom_affiche(self) -> str:
        if self.personne_id:
            return f"{self.personne.prenoms} {self.personne.nom}".strip()
        return self.get_full_name() or self.username

    def a_permission(self, code: str) -> bool:
        """RG11 : un agent n'agit que s'il possède la permission correspondante."""
        if not self.is_active or self.statut_compte != StatutCompte.ACTIF:
            return False
        if self.est_super_admin:
            return False  # le super administrateur gère les agents, il ne traite pas les dossiers
        if not self.est_agent:
            return False
        return self.permissions_agent.filter(code=code).exists()

    def desactiver(self) -> None:
        self.statut_compte = StatutCompte.DESACTIVE
        self.is_active = False
        self.save(update_fields=["statut_compte", "is_active"])

    def activer(self) -> None:
        self.statut_compte = StatutCompte.ACTIF
        self.is_active = True
        self.save(update_fields=["statut_compte", "is_active"])
