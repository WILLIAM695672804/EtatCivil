"""Journaux des actions (RG12) : entrées immuables."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class TypeAuteur(models.TextChoices):
    AGENT = "AGENT", "Agent d'état civil"
    ADMIN = "ADMIN", "Super administrateur"


class EntreeJournalQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("RG12 : les entrées du journal ne sont pas modifiables.")

    def delete(self):
        raise ValidationError("RG12 : les entrées du journal ne sont pas supprimables.")


class EntreeJournal(models.Model):
    """Les deux journaux (agents / administrateur) partagent une table, distingués par type_auteur."""

    type_auteur = models.CharField(max_length=5, choices=TypeAuteur.choices)
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="entrees_journal")
    action = models.CharField(max_length=60)
    objet_type = models.CharField(max_length=30, blank=True)
    objet_reference = models.CharField(max_length=40, blank=True)
    details = models.TextField(blank=True)
    horodatage = models.DateTimeField(auto_now_add=True)

    objects = EntreeJournalQuerySet.as_manager()

    class Meta:
        ordering = ["-horodatage", "-pk"]
        verbose_name = "entrée de journal"
        verbose_name_plural = "journal"

    def __str__(self) -> str:
        return f"{self.horodatage:%d/%m/%Y %H:%M} {self.auteur} {self.action}"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("RG12 : les entrées du journal ne sont pas modifiables.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("RG12 : les entrées du journal ne sont pas supprimables.")
