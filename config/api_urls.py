"""Routes de l'API REST (préfixe /api/)."""
from django.urls import path

from apps.comptes import api as comptes
from apps.notifications import api as notifications

urlpatterns = [
    # Authentification et profil
    path("auth/csrf/", comptes.csrf),
    path("auth/inscription/", comptes.inscription),
    path("auth/connexion/", comptes.connexion),
    path("auth/deconnexion/", comptes.deconnexion),
    path("auth/moi/", comptes.moi),
    # Notifications
    path("notifications/", notifications.notifications),
    path("notifications/compteur/", notifications.compteur),
    path("notifications/tout-lire/", notifications.tout_lire),
    path("notifications/<int:pk>/lue/", notifications.marquer_lue),
    # Super administrateur
    path("admin/statistiques/", comptes.statistiques_admin),
    path("admin/permissions/", comptes.permissions_disponibles),
    path("admin/agents/", comptes.agents),
    path("admin/agents/<int:pk>/statut/", comptes.agent_statut),
    path("admin/agents/<int:pk>/permissions/", comptes.agent_permissions),
    path("admin/agents/<int:pk>/reinitialiser/", comptes.agent_reinitialiser),
]
