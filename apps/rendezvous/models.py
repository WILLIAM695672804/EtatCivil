"""Créneaux de disponibilité et rendez-vous (BF4)."""
from django.conf import settings
from django.db import models


class StatutRdv(models.TextChoices):
    PLANIFIE = "PLANIFIE", "Planifié"
    CONFIRME = "CONFIRME", "Confirmé"
    ANNULE = "ANNULE", "Annulé"
    HONORE = "HONORE", "Honoré"


STATUTS_ACTIFS = [StatutRdv.PLANIFIE, StatutRdv.CONFIRME]


class Creneau(models.Model):
    date = models.DateField()
    heure_debut = models.TimeField()
    heure_fin = models.TimeField()
    capacite = models.PositiveSmallIntegerField(default=5)
    centre = models.CharField(max_length=100)
    cree_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["date", "heure_debut"]
        verbose_name = "créneau"
        constraints = [
            models.UniqueConstraint(fields=["date", "heure_debut", "centre"], name="creneau_unique"),
            models.CheckConstraint(condition=models.Q(heure_fin__gt=models.F("heure_debut")), name="creneau_heures"),
        ]

    def __str__(self) -> str:
        return f"{self.date:%d/%m/%Y} {self.heure_debut:%H:%M}-{self.heure_fin:%H:%M}"

    @property
    def nb_reservations(self) -> int:
        return self.rendezvous.filter(statut__in=STATUTS_ACTIFS).count()

    @property
    def places_restantes(self) -> int:
        """Donnée calculée du dictionnaire de données."""
        return max(self.capacite - self.nb_reservations, 0)


class RendezVous(models.Model):
    """Composition : un rendez-vous n'existe pas sans sa demande."""

    demande = models.ForeignKey("registre.Demande", on_delete=models.CASCADE, related_name="rendezvous")
    creneau = models.ForeignKey(Creneau, on_delete=models.PROTECT, related_name="rendezvous")
    statut = models.CharField(max_length=10, choices=StatutRdv.choices, default=StatutRdv.PLANIFIE)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["creneau__date", "creneau__heure_debut"]
        verbose_name = "rendez-vous"
        verbose_name_plural = "rendez-vous"

    def __str__(self) -> str:
        return f"RDV {self.demande.reference} – {self.creneau}"
