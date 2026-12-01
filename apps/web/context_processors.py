"""Navigation adaptative selon le rôle (et les permissions de l'agent, RG11)."""
from apps.comptes.models import CodePermission

NAV_CITOYEN = [
    ("accueil", "Accueil", "/accueil/"),
    ("demandes", "Demandes", "/demandes/"),
    ("rdv", "Rendez-vous", "/rendez-vous/"),
    ("actes", "Actes", "/actes/"),
    ("cloche", "Notifications", "/notifications/"),
]
NAV_CITOYEN_LATERAL = [e for e in NAV_CITOYEN if e[0] != "cloche"] + [
    ("coeur", "Situation matrimoniale", "/situation-matrimoniale/"),
    ("demandes", "Justificatifs", "/justificatifs/"),
    ("cloche", "Notifications", "/notifications/"),
    ("profil", "Mon profil", "/profil/"),
]


def navigation(request):
    u = getattr(request, "user", None)
    if not u or not u.is_authenticated:
        return {}
    if u.est_citoyen:
        bas, laterale, espace = NAV_CITOYEN, NAV_CITOYEN_LATERAL, "Espace citoyen"
    elif u.est_agent:
        laterale = [("accueil", "Tableau de bord", "/agent/"), ("demandes", "Demandes", "/agent/demandes/"),
                    ("rdv", "Rendez-vous", "/agent/rendez-vous/")]
        if u.a_permission(CodePermission.VALIDER_JUSTIFICATIF):
            laterale.append(("actes", "Justificatifs", "/agent/justificatifs/"))
        laterale.append(("cloche", "Notifications", "/notifications/"))
        bas, espace = [], "Espace agent"
    else:
        laterale = [("accueil", "Tableau de bord", "/administration/"),
                    ("agents", "Comptes agents", "/administration/agents/"),
                    ("journal", "Journaux", "/administration/journal/"),
                    ("cloche", "Notifications", "/notifications/")]
        bas, espace = [], "Super administration"
    chemin = request.path

    def actif(url):
        racines = {"/accueil/", "/agent/", "/administration/"}
        return chemin == url if url in racines else chemin.startswith(url)

    return {
        "nav_bas": [(i, l, url, actif(url)) for i, l, url in bas],
        "nav_laterale": [(i, l, url, actif(url)) for i, l, url in laterale],
        "nom_espace": espace,
        "bureau": not u.est_citoyen,
    }
