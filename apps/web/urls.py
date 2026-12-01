from django.urls import path

from .views import A, C, JUSTIFICATIFS, S, connexion, inscription, page, racine

app_name = "web"

urlpatterns = [
    path("", racine, name="racine"),
    path("connexion/", connexion, name="connexion"),
    path("inscription/", inscription, name="inscription"),
    path("notifications/", page("commun/notifications.html"), name="notifications"),
    # Citoyen (mobile d'abord)
    path("accueil/", page("citoyen/accueil.html", C), name="accueil"),
    path("demandes/", page("citoyen/demandes.html", C), name="demandes"),
    path("demandes/nouvelle/", page("citoyen/nouvelle_demande.html", C), name="nouvelle_demande"),
    path("demandes/naissance/", page("citoyen/demande_naissance.html", C), name="demande_naissance"),
    path("demandes/mariage/", page("citoyen/demande_mariage.html", C), name="demande_mariage"),
    path("demandes/<str:reference>/", page("citoyen/demande_detail.html", C), name="demande_detail"),
    path("rendez-vous/", page("citoyen/rendez_vous.html", C), name="rendez_vous"),
    path("actes/", page("citoyen/actes.html", C), name="actes"),
    path("actes/<str:numero>/", page("citoyen/acte_detail.html", C), name="acte_detail"),
    path("situation-matrimoniale/", page("citoyen/situation.html", C), name="situation"),
    path("justificatifs/", page("citoyen/justificatifs.html", C), name="justificatifs"),
    path("profil/", page("citoyen/profil.html", C), name="profil"),
    # Agent d'état civil (bureau d'abord)
    path("agent/", page("agent/accueil.html", A), name="agent_accueil"),
    path("agent/demandes/", page("agent/demandes.html", A), name="agent_demandes"),
    path("agent/rendez-vous/", page("agent/rendez_vous.html", A), name="agent_rdv"),
    path("agent/justificatifs/", page("agent/justificatifs.html", A, JUSTIFICATIFS), name="agent_justificatifs"),
    # Super administrateur
    path("administration/", page("admin/accueil.html", S), name="admin_accueil"),
    path("administration/agents/", page("admin/agents.html", S), name="admin_agents"),
    path("administration/agents/<int:pk>/permissions/", page("admin/permissions.html", S), name="admin_permissions"),
    path("administration/journal/", page("admin/journal.html", S), name="admin_journal"),
]
