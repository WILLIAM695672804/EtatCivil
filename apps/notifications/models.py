"""Centre de notifications : chaque modale et chaque toast y est conservé."""
from django.conf import settings
from django.db import models


class Niveau(models.TextChoices):
    SUCCES = "SUCCES", "Succès"
    INFO = "INFO", "Information"
    ALERTE = "ALERTE", "Alerte"
    ERREUR = "ERREUR", "Erreur"


class Affichage(models.TextChoices):
    TOAST = "TOAST", "Notification flottante"
    MODALE = "MODALE", "Modale"
    AUCUN = "AUCUN", "Centre de notifications seulement"


class Notification(models.Model):
    destinataire = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    titre = models.CharField(max_length=120)
    message = models.TextField()
    niveau = models.CharField(max_length=6, choices=Niveau.choices, default=Niveau.INFO)
    affichage = models.CharField(max_length=6, choices=Affichage.choices, default=Affichage.TOAST)
    lien = models.CharField(max_length=200, blank=True, help_text="URL de l'objet concerné")
    lue = models.BooleanField(default=False)
    date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-pk"]

    def __str__(self) -> str:
        return self.titre
