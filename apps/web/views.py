"""Pages web. Le HTML est servi par Django ; les données passent par l'API REST (fetch)."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie

from apps.comptes.models import CodePermission


def accueil_du_role(user) -> str:
    if user.est_citoyen:
        return "/accueil/"
    if user.est_agent:
        return "/notifications/"  # espace agent : itération 3
    return "/notifications/"  # espace du super administrateur : itération 3


def page(template, role=None, permission=None):
    """Fabrique une vue : connexion obligatoire, contrôle du rôle (et de la permission, RG11)."""

    @login_required
    @ensure_csrf_cookie
    def vue(request, **kwargs):
        u = request.user
        if role and u.role != role:
            return redirect(accueil_du_role(u))
        if permission and not u.a_permission(permission):
            return redirect(accueil_du_role(u))
        return render(request, template, kwargs)

    return vue


def racine(request):
    if request.user.is_authenticated:
        return redirect(accueil_du_role(request.user))
    return redirect("/connexion/")


@ensure_csrf_cookie
def connexion(request):
    if request.user.is_authenticated:
        return redirect(accueil_du_role(request.user))
    return render(request, "public/connexion.html")


@ensure_csrf_cookie
def inscription(request):
    if request.user.is_authenticated:
        return redirect(accueil_du_role(request.user))
    return render(request, "public/inscription.html")


C, A, S = "CITOYEN", "AGENT", "SUPER_ADMIN"
JUSTIFICATIFS = CodePermission.VALIDER_JUSTIFICATIF  # RG11
