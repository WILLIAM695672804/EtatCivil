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
    path("profil/", page("citoyen/profil.html", C), name="profil"),
]
