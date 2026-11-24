"""Routes de l'API REST (préfixe /api/)."""
from django.urls import path

from apps.notifications import api as notifications

urlpatterns = [
    # Notifications
    path("notifications/", notifications.notifications),
    path("notifications/compteur/", notifications.compteur),
    path("notifications/tout-lire/", notifications.tout_lire),
    path("notifications/<int:pk>/lue/", notifications.marquer_lue),
]
