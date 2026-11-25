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
    path("profil/", page("citoyen/profil.html", C), name="profil"),
]
