"""Gestion des comptes : inscription, création d'agents, mots de passe (BF1, RG1)."""
import secrets
import string

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from apps.journal.services import journaliser
from apps.notifications.models import Affichage, Niveau
from apps.notifications.services import notifier
from apps.registre.models import Personne

from .exceptions import ErreurSaisie, RegleMetierErreur
from .models import Permission, Role, StatutCompte, Utilisateur

# Alphabet sans caractères ambigus (0/O, 1/l/I) pour un mot de passe recopiable.
_LETTRES = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ"
_CHIFFRES = "23456789"
_SYMBOLES = "#$%&*+-=?@"


def generer_mot_de_passe(longueur: int | None = None) -> str:
    """RG1 : mot de passe aléatoire généré par le système (module `secrets`)."""
    longueur = longueur or settings.ETATCIVIL["LONGUEUR_MOT_DE_PASSE"]
    alphabet = _LETTRES + _CHIFFRES + _SYMBOLES
    while True:
        mdp = "".join(secrets.choice(alphabet) for _ in range(longueur))
        if (any(c.islower() for c in mdp) and any(c.isupper() for c in mdp)
                and any(c in _CHIFFRES for c in mdp) and any(c in _SYMBOLES for c in mdp)):
            return mdp


def _identifiant_citoyen() -> str:
    while True:
        ident = f"CIT-{secrets.randbelow(90000) + 10000}"
        if not Utilisateur.objects.filter(username=ident).exists():
            return ident


def _identifiant_sequentiel(prefixe: str, role: str) -> str:
    n = Utilisateur.objects.filter(role=role).count() + 1
    while Utilisateur.objects.filter(username=f"{prefixe}-{n:04d}").exists():
        n += 1
    return f"{prefixe}-{n:04d}"


def envoyer_identifiants(utilisateur: Utilisateur, mot_de_passe: str) -> None:
    if not utilisateur.email:
        return
    send_mail(
        "Vos identifiants – État civil en ligne",
        (
            f"Bonjour {utilisateur.nom_affiche},\n\n"
            f"Votre compte a été créé.\nIdentifiant : {utilisateur.username}\n"
            f"Mot de passe : {mot_de_passe}\n\n"
            "Conservez ce mot de passe : il a été généré par le système et ne sera plus affiché."
        ),
        None,
        [utilisateur.email],
        fail_silently=True,
    )


@transaction.atomic
def inscrire_citoyen(donnees: dict) -> tuple[Utilisateur, str]:
    """Le citoyen crée seul son compte. Renvoie le compte et le mot de passe en clair (affiché une fois)."""
    cni = donnees["numero_cni"].strip().upper()
    personne = Personne.objects.filter(numero_cni=cni).first()
    if personne is not None:
        if hasattr(personne, "compte"):
            raise ErreurSaisie({"numero_cni": "Un compte existe déjà pour ce numéro de CNI. Connectez-vous ou contactez le service d'état civil."})
        if personne.est_decede:
            raise RegleMetierErreur("Inscription impossible", "Cette personne est enregistrée comme décédée.", "Présentez-vous au service d'état civil.")
        if personne.nom.upper() != donnees["nom"].strip().upper() or personne.date_naissance != donnees["date_naissance"]:
            raise ErreurSaisie({"numero_cni": "Ce numéro de CNI est déjà enregistré avec une autre identité. Vérifiez votre saisie."})
    else:
        personne = Personne.objects.create(
            numero_cni=cni,
            nom=donnees["nom"].strip().upper(),
            prenoms=donnees["prenoms"].strip(),
            sexe=donnees["sexe"],
            date_naissance=donnees["date_naissance"],
            lieu_naissance=donnees["lieu_naissance"].strip(),
            nationalite=donnees.get("nationalite") or "Camerounaise",
            profession=donnees.get("profession", ""),
            adresse=donnees.get("adresse", ""),
        )
    mot_de_passe = generer_mot_de_passe()
    utilisateur = Utilisateur(
        username=_identifiant_citoyen(),
        role=Role.CITOYEN,
        personne=personne,
        first_name=personne.prenoms,
        last_name=personne.nom,
        email=donnees.get("email", ""),
        telephone=donnees.get("telephone", ""),
    )
    utilisateur.set_password(mot_de_passe)
    utilisateur.save()
    envoyer_identifiants(utilisateur, mot_de_passe)
    notifier(
        utilisateur, "Bienvenue", f"Votre compte {utilisateur.username} a été créé.",
        Niveau.SUCCES, Affichage.AUCUN, "/profil/",
    )
    return utilisateur, mot_de_passe


@transaction.atomic
def creer_agent(admin: Utilisateur, donnees: dict, codes_permissions: list[str]) -> tuple[Utilisateur, str]:
    if not admin.est_super_admin:
        raise RegleMetierErreur("Accès refusé", "Seul le super administrateur crée des comptes agents.", code_http=403)
    mot_de_passe = generer_mot_de_passe()
    agent = Utilisateur(
        username=_identifiant_sequentiel("AGT", Role.AGENT),
        role=Role.AGENT,
        first_name=donnees["prenoms"].strip(),
        last_name=donnees["nom"].strip().upper(),
        email=donnees.get("email", ""),
        telephone=donnees.get("telephone", ""),
        cree_par=admin,
    )
    agent.set_password(mot_de_passe)
    agent.save()
    agent.permissions_agent.set(Permission.objects.filter(code__in=codes_permissions))
    envoyer_identifiants(agent, mot_de_passe)
    journaliser(admin, "CREER_AGENT", "Utilisateur", agent.username,
                f"Permissions : {', '.join(sorted(codes_permissions)) or 'aucune'}")
    return agent, mot_de_passe


def changer_statut_agent(admin: Utilisateur, agent: Utilisateur, actif: bool) -> Utilisateur:
    if not admin.est_super_admin or not agent.est_agent:
        raise RegleMetierErreur("Accès refusé", "Action réservée au super administrateur, sur un compte agent.", code_http=403)
    if actif:
        agent.activer()
    else:
        agent.desactiver()
    journaliser(admin, "ACTIVER_AGENT" if actif else "DESACTIVER_AGENT", "Utilisateur", agent.username)
    return agent


def definir_permissions(admin: Utilisateur, agent: Utilisateur, codes: list[str]) -> Utilisateur:
    if not admin.est_super_admin or not agent.est_agent:
        raise RegleMetierErreur("Accès refusé", "Action réservée au super administrateur, sur un compte agent.", code_http=403)
    avant = set(agent.permissions_agent.values_list("code", flat=True))
    agent.permissions_agent.set(Permission.objects.filter(code__in=codes))
    apres = set(codes)
    journaliser(admin, "MODIFIER_PERMISSIONS", "Utilisateur", agent.username,
                f"Ajoutées : {sorted(apres - avant)} ; retirées : {sorted(avant - apres)}")
    return agent


def reinitialiser_mot_de_passe(admin: Utilisateur, agent: Utilisateur) -> str:
    if not admin.est_super_admin or not agent.est_agent:
        raise RegleMetierErreur("Accès refusé", "Action réservée au super administrateur.", code_http=403)
    mdp = generer_mot_de_passe()
    agent.set_password(mdp)
    agent.save(update_fields=["password"])
    journaliser(admin, "REINITIALISER_MOT_DE_PASSE", "Utilisateur", agent.username)
    return mdp


def compte_actif(utilisateur: Utilisateur) -> bool:
    return utilisateur.is_active and utilisateur.statut_compte == StatutCompte.ACTIF
