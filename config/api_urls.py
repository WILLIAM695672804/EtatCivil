"""Routes de l'API REST (préfixe /api/)."""
from django.urls import path

from apps.comptes import api as comptes
from apps.journal import api as journal
from apps.notifications import api as notifications
from apps.registre import api as registre
from apps.registre import api_justificatifs as justificatifs
from apps.rendezvous import api as rdv

urlpatterns = [
    # Authentification et profil
    path("auth/csrf/", comptes.csrf),
    path("auth/inscription/", comptes.inscription),
    path("auth/connexion/", comptes.connexion),
    path("auth/deconnexion/", comptes.deconnexion),
    path("auth/moi/", comptes.moi),
    # Demandes
    path("demandes/", registre.demandes),
    path("demandes/naissance/", registre.demande_naissance),
    path("demandes/mariage/", registre.demande_mariage),
    path("demandes/<str:reference>/", registre.demande_detail),
    path("demandes/<str:reference>/statut/", registre.demande_statut),
    path("demandes/<str:reference>/acte/", registre.demande_acte),
    # Actes
    path("actes/", registre.actes),
    path("actes/<str:numero>/", registre.acte_detail),
    path("actes/<str:numero>/pdf/", registre.acte_pdf),
    # Situation matrimoniale et justificatifs de décès / divorce (BF6, BF8)
    path("situation-matrimoniale/", registre.situation_matrimoniale),
    path("justificatifs/", justificatifs.justificatifs),
    path("justificatifs/<int:pk>/", justificatifs.justificatif_detail),
    path("justificatifs/<int:pk>/fichier/", justificatifs.justificatif_fichier),
    path("justificatifs/<int:pk>/valider/", justificatifs.justificatif_valider),
    path("justificatifs/<int:pk>/rejeter/", justificatifs.justificatif_rejeter),
    # Rendez-vous
    path("creneaux/", rdv.creneaux),
    path("creneaux/generer/", rdv.generer_creneaux),
    path("rendez-vous/", rdv.rendez_vous),
    path("rendez-vous/<int:pk>/annuler/", rdv.annuler),
    path("rendez-vous/<int:pk>/statut/", rdv.statut),
    # Notifications
    path("notifications/", notifications.notifications),
    path("notifications/compteur/", notifications.compteur),
    path("notifications/tout-lire/", notifications.tout_lire),
    path("notifications/<int:pk>/lue/", notifications.marquer_lue),
    # Tableaux de bord
    path("agent/statistiques/", registre.statistiques_agent),
    # Super administrateur
    path("admin/statistiques/", comptes.statistiques_admin),
    path("admin/permissions/", comptes.permissions_disponibles),
    path("admin/agents/", comptes.agents),
    path("admin/agents/<int:pk>/statut/", comptes.agent_statut),
    path("admin/agents/<int:pk>/permissions/", comptes.agent_permissions),
    path("admin/agents/<int:pk>/reinitialiser/", comptes.agent_reinitialiser),
    path("admin/journal/", journal.journal_agents),
    path("admin/journal/mes-actions/", journal.journal_super_admin),
]
