"""Fabriques de données pour les tests."""
from datetime import date, timedelta

from django.utils import timezone

from apps.comptes.models import Permission, Role, Utilisateur
from apps.registre.models import EtatMariage, Mariage, Personne, RegimeMatrimonial, Sexe

_compteur = {"n": 0}


def _suivant() -> int:
    _compteur["n"] += 1
    return _compteur["n"]


def personne(sexe=Sexe.MASCULIN, age=30, **kw) -> Personne:
    n = _suivant()
    valeurs = dict(
        numero_cni=f"{100000000 + n}", nom=f"NOM{n}", prenoms=f"Prenom{n}", sexe=sexe,
        date_naissance=timezone.localdate() - timedelta(days=365 * age + 10), lieu_naissance="Douala",
    )
    valeurs.update(kw)
    return Personne.objects.create(**valeurs)


def citoyen(sexe=Sexe.MASCULIN, mot_de_passe="Motdepasse#2026", **kw) -> Utilisateur:
    p = personne(sexe=sexe, **kw)
    u = Utilisateur(username=f"CIT-{10000 + _suivant()}", role=Role.CITOYEN, personne=p)
    u.set_password(mot_de_passe)
    u.save()
    return u


def agent(*codes, mot_de_passe="Motdepasse#2026") -> Utilisateur:
    u = Utilisateur(username=f"AGT-{_suivant():04d}", role=Role.AGENT, first_name="Awa", last_name="AGENT")
    u.set_password(mot_de_passe)
    u.save()
    u.permissions_agent.set(Permission.objects.filter(code__in=codes))
    return u


def super_admin(mot_de_passe="Motdepasse#2026") -> Utilisateur:
    return Utilisateur.objects.create_superuser(f"ADM-{_suivant():04d}", None, mot_de_passe)


def mariage(epoux, epouse, regime=RegimeMatrimonial.POLYGAMIE, etat=EtatMariage.EN_COURS) -> Mariage:
    return Mariage.objects.create(
        numero_mariage=f"M-T-{_suivant()}", epoux=epoux, epouse=epouse, regime=regime,
        date_celebration=date(2015, 6, 1), lieu_celebration="Douala", etat=etat,
        date_dissolution=None if etat == EtatMariage.EN_COURS else date(2020, 1, 1),
    )


def saisie_personne(p: Personne) -> dict:
    return {"numero_cni": p.numero_cni, "nom": p.nom, "prenoms": p.prenoms, "sexe": p.sexe,
            "date_naissance": p.date_naissance.isoformat(), "lieu_naissance": p.lieu_naissance}
