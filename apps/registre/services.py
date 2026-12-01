"""Logique métier du registre : demandes, contrôle matrimonial, actes et confidentialité."""
from dataclasses import dataclass

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.comptes.exceptions import ErreurSaisie, RegleMetierErreur
from apps.comptes.models import CodePermission, Utilisateur
from apps.journal.services import journaliser
from apps.notifications.models import Affichage, Niveau
from apps.notifications.services import notifier

from .models import (
    Acte, Compteur, Demande, DemandeMariage, DemandeNaissance, EtatMariage, HistoriqueStatut,
    Mariage, Personne, RegimeMatrimonial, Sexe, StatutDemande, TRANSITIONS_STATUT, TypeActe,
)

MARCHE_A_SUIVRE_DISSOLUTION = (
    "Si un mariage précédent a pris fin (décès du conjoint ou divorce), déposez l'acte de décès "
    "ou le jugement de divorce scanné depuis « Ma situation matrimoniale ». Après sa validation "
    "par un agent autorisé, vous pourrez renouveler la demande."
)


# ---------------------------------------------------------------------------
# Références uniques
# ---------------------------------------------------------------------------
def prochaine_valeur(prefixe: str) -> str:
    """Génère PREFIXE-AAAA-NNNNNN de façon atomique (une ligne de compteur par préfixe et par année)."""
    annee = timezone.localdate().year
    cle = f"{prefixe}-{annee}"
    with transaction.atomic():
        compteur, _ = Compteur.objects.select_for_update().get_or_create(cle=cle)
        Compteur.objects.filter(pk=compteur.pk).update(valeur=F("valeur") + 1)
        compteur.refresh_from_db()
    return f"{cle}-{compteur.valeur:06d}"


# ---------------------------------------------------------------------------
# Contrôle de la situation matrimoniale (RG5, RG6, RG7)
# ---------------------------------------------------------------------------
@dataclass
class Decision:
    autorise: bool
    motif: str = ""
    regle: str = ""


def verifier_personne(personne: Personne, regime: str) -> Decision:
    """Applique RG5 à RG7 à un futur conjoint."""
    if personne.est_decede:
        return Decision(False, f"{personne.nom_complet} est enregistré(e) comme décédé(e).", "RG9")
    en_cours = list(personne.mariages_en_cours())
    nb = len(en_cours)
    if personne.sexe == Sexe.FEMININ:
        if nb > 0:
            return Decision(False, f"{personne.nom_complet} a déjà un mariage en cours. "
                                   "Une femme ne peut contracter un nouveau mariage tant que le précédent n'est pas dissous.", "RG6")
        return Decision(True)
    # Homme
    if nb == 0:
        return Decision(True)
    if regime == RegimeMatrimonial.MONOGAMIE:
        return Decision(False, f"{personne.nom_complet} a déjà un mariage en cours : "
                               "le régime de la monogamie exige qu'aucun autre mariage ne soit en cours.", "RG5")
    if any(m.regime == RegimeMatrimonial.MONOGAMIE for m in en_cours):
        return Decision(False, f"{personne.nom_complet} a un mariage en cours sous le régime de la monogamie : "
                               "aucun nouveau mariage n'est possible tant qu'il n'est pas dissous.", "RG5")
    maximum = settings.ETATCIVIL["NB_MAX_MARIAGES_POLYGAMIE"]
    if nb >= maximum:
        return Decision(False, f"{personne.nom_complet} a déjà {nb} mariages en cours : "
                               f"le régime de la polygamie en autorise au plus {maximum}.", "RG7")
    return Decision(True)


def controler_situation_matrimoniale(epoux: Personne, epouse: Personne, regime: str) -> Decision:
    if epoux.pk and epoux.pk == epouse.pk:
        return Decision(False, "Les deux futurs époux doivent être deux personnes différentes.")
    if epoux.sexe != Sexe.MASCULIN or epouse.sexe != Sexe.FEMININ:
        return Decision(False, "Le mariage unit un homme (époux) et une femme (épouse).")
    for p in (epoux, epouse):
        if p.pk:
            d = verifier_personne(p, regime)
            if not d.autorise:
                return d
    if epoux.pk and epouse.pk and Mariage.objects.filter(epoux=epoux, epouse=epouse, etat=EtatMariage.EN_COURS).exists():
        return Decision(False, "Ces deux personnes sont déjà mariées ensemble.")
    return Decision(True)


def _refuser(decision: Decision):
    raise RegleMetierErreur(
        "Mariage impossible", decision.motif, MARCHE_A_SUIVRE_DISSOLUTION, decision.regle,
    )


# ---------------------------------------------------------------------------
# Personnes
# ---------------------------------------------------------------------------
CHAMPS_PERSONNE = ("nom", "prenoms", "sexe", "date_naissance", "heure_naissance", "lieu_naissance",
                   "nationalite", "profession", "adresse")


def trouver_ou_creer_personne(donnees: dict, prefixe_champ: str, sexe_attendu: str | None = None) -> Personne:
    """Retrouve une personne par sa CNI ou en crée une (pas de ressaisie : WCAG 3.3.7)."""
    if donnees.get("id"):
        personne = Personne.objects.filter(pk=donnees["id"]).first()
        if personne is None:
            raise ErreurSaisie({f"{prefixe_champ}.id": "Personne introuvable."})
    else:
        cni = (donnees.get("numero_cni") or "").strip().upper() or None
        personne = Personne.objects.filter(numero_cni=cni).first() if cni else None
        if personne is not None:
            if personne.nom.upper() != (donnees.get("nom") or "").strip().upper():
                raise ErreurSaisie({f"{prefixe_champ}.numero_cni":
                                    "Ce numéro de CNI est enregistré sous un autre nom. Vérifiez la saisie."})
        else:
            valeurs = {k: donnees.get(k) for k in CHAMPS_PERSONNE if donnees.get(k) not in (None, "")}
            valeurs["nom"] = valeurs.get("nom", "").strip().upper()
            personne = Personne(numero_cni=cni, **valeurs)
            personne.full_clean()
            personne.save()
    if sexe_attendu and personne.sexe != sexe_attendu:
        raise ErreurSaisie({f"{prefixe_champ}.sexe": "Le sexe ne correspond pas au rôle choisi."})
    return personne


# ---------------------------------------------------------------------------
# Création des demandes (BF2, BF3)
# ---------------------------------------------------------------------------
def _historiser(demande: Demande, ancien: str, nouveau: str, auteur, commentaire: str = "") -> None:
    HistoriqueStatut.objects.create(demande=demande, ancien_statut=ancien, nouveau_statut=nouveau,
                                    auteur=auteur, commentaire=commentaire)


def _exiger_citoyen(utilisateur: Utilisateur) -> Personne:
    if not utilisateur.est_citoyen or utilisateur.personne_id is None:
        raise RegleMetierErreur("Accès refusé", "Seul un citoyen peut déposer une demande.", code_http=403)
    return utilisateur.personne


@transaction.atomic
def creer_demande_naissance(utilisateur: Utilisateur, donnees: dict) -> DemandeNaissance:
    moi = _exiger_citoyen(utilisateur)
    pere = trouver_ou_creer_personne(donnees["pere"], "pere", Sexe.MASCULIN) if donnees.get("pere") else None
    mere = trouver_ou_creer_personne(donnees["mere"], "mere", Sexe.FEMININ) if donnees.get("mere") else None
    if pere is None and mere is None:
        raise ErreurSaisie({"pere.nom": "Renseignez au moins l'un des deux parents."})
    lien = donnees.get("declarant_lien", "AUTRE")
    if lien == "PERE" and pere != moi:
        raise ErreurSaisie({"declarant_lien": "Vous avez indiqué être le père : le père doit être vous."})
    if lien == "MERE" and mere != moi:
        raise ErreurSaisie({"declarant_lien": "Vous avez indiqué être la mère : la mère doit être vous."})

    e = donnees["enfant"]
    enfant = Personne(
        nom=e["nom"].strip().upper(), prenoms=e["prenoms"].strip(), sexe=e["sexe"],
        date_naissance=e["date_naissance"], heure_naissance=e.get("heure_naissance"),
        lieu_naissance=e["lieu_naissance"].strip(), nationalite=e.get("nationalite") or "Camerounaise",
        pere=pere, mere=mere,
    )
    enfant.full_clean()
    for parent, champ in ((pere, "pere"), (mere, "mere")):
        if parent and parent.date_naissance >= enfant.date_naissance:
            raise ErreurSaisie({f"{champ}.date_naissance": "Un parent doit être né avant l'enfant."})
    enfant.save()

    demande = DemandeNaissance.objects.create(
        reference=prochaine_valeur("NAI"), type_acte=TypeActe.NAISSANCE, demandeur=utilisateur,
        enfant=enfant, centre_etat_civil=donnees.get("centre_etat_civil") or settings.ETATCIVIL["CENTRE_PAR_DEFAUT"],
        declarant_lien=lien, commentaire=donnees.get("commentaire", ""),
    )
    _historiser(demande, "", StatutDemande.ENREGISTREE, utilisateur, "Demande enregistrée par le citoyen.")
    notifier(utilisateur, "Demande enregistrée",
             f"Votre demande d'acte de naissance est enregistrée sous la référence {demande.reference}. "
             "Prenez rendez-vous pour les formalités au centre.",
             Niveau.SUCCES, Affichage.TOAST, f"/demandes/{demande.reference}/")
    return demande


@transaction.atomic
def creer_demande_mariage(utilisateur: Utilisateur, donnees: dict) -> DemandeMariage:
    _exiger_citoyen(utilisateur)
    regime = donnees["regime"]
    epoux = trouver_ou_creer_personne(donnees["epoux"], "epoux", Sexe.MASCULIN)
    epouse = trouver_ou_creer_personne(donnees["epouse"], "epouse", Sexe.FEMININ)
    if utilisateur.personne_id not in (epoux.pk, epouse.pk):
        raise ErreurSaisie({"epoux.numero_cni": "Vous devez être l'un des deux futurs époux."})
    if donnees["date_celebration_prevue"] < timezone.localdate():
        raise ErreurSaisie({"date_celebration_prevue": "La date de célébration doit être aujourd'hui ou plus tard."})
    for p, champ in ((epoux, "epoux"), (epouse, "epouse")):
        age = (donnees["date_celebration_prevue"] - p.date_naissance).days // 365
        if age < 18:
            raise ErreurSaisie({f"{champ}.date_naissance": "Chaque futur époux doit avoir au moins 18 ans à la date de célébration."})

    decision = controler_situation_matrimoniale(epoux, epouse, regime)
    if not decision.autorise:
        # La demande n'est pas créée (fragment « break » du diagramme de séquence) ;
        # l'exception annule aussi les personnes créées dans cette transaction.
        _refuser(decision)

    demande = DemandeMariage.objects.create(
        reference=prochaine_valeur("MAR"), type_acte=TypeActe.MARIAGE, demandeur=utilisateur,
        epoux=epoux, epouse=epouse, regime=regime,
        date_celebration_prevue=donnees["date_celebration_prevue"],
        lieu_celebration=donnees.get("lieu_celebration") or settings.ETATCIVIL["CENTRE_PAR_DEFAUT"],
        commentaire=donnees.get("commentaire", ""),
    )
    _historiser(demande, "", StatutDemande.ENREGISTREE, utilisateur, "Demande enregistrée par le citoyen.")
    notifier(utilisateur, "Demande enregistrée",
             f"Votre demande d'acte de mariage est enregistrée sous la référence {demande.reference}.",
             Niveau.SUCCES, Affichage.TOAST, f"/demandes/{demande.reference}/")
    return demande


# ---------------------------------------------------------------------------
# Traitement administratif (BF5)
# ---------------------------------------------------------------------------
def exiger_permission(agent: Utilisateur, code: str) -> None:
    if not agent.a_permission(code):
        raise RegleMetierErreur(
            "Accès refusé",
            f"Vous n'avez pas la permission « {CodePermission(code).label} ».",
            "Demandez au super administrateur de vous l'attribuer.", "RG11", code_http=403,
        )


@transaction.atomic
def changer_statut(agent: Utilisateur, demande: Demande, nouveau: str, commentaire: str = "",
                   date_celebration_effective=None) -> Demande:
    exiger_permission(agent, CodePermission.TRAITER_DEMANDES)
    demande = Demande.objects.select_for_update().get(pk=demande.pk)
    ancien = demande.statut
    if nouveau not in TRANSITIONS_STATUT.get(ancien, set()):
        raise RegleMetierErreur(
            "Changement de statut impossible",
            f"Une demande « {StatutDemande(ancien).label} » ne peut pas passer à « {StatutDemande(nouveau).label} ».",
        )
    if nouveau == StatutDemande.REJETEE and not commentaire.strip():
        raise ErreurSaisie({"commentaire": "Indiquez le motif du rejet : il sera communiqué au citoyen."})

    if nouveau == StatutDemande.VALIDEE and demande.type_acte == TypeActe.MARIAGE:
        _creer_mariage(demande.demandemariage, date_celebration_effective)

    demande.statut = nouveau
    demande.agent_traitant = agent
    if nouveau == StatutDemande.REJETEE:
        demande.motif_rejet = commentaire.strip()
    demande.save(update_fields=["statut", "agent_traitant", "motif_rejet"])
    _historiser(demande, ancien, nouveau, agent, commentaire)
    journaliser(agent, "CHANGER_STATUT", "Demande", demande.reference,
                f"{ancien} → {nouveau}" + (f" ; {commentaire}" if commentaire else ""))
    message = f"Votre demande {demande.reference} est passée au statut « {StatutDemande(nouveau).label} »."
    if nouveau == StatutDemande.REJETEE:
        message += f" Motif : {commentaire.strip()}"
    if nouveau == StatutDemande.FORMALITES_A_FAIRE:
        message += " Prenez rendez-vous pour effectuer les formalités au centre."
    notifier(demande.demandeur, "Mise à jour de votre demande", message,
             Niveau.ERREUR if nouveau == StatutDemande.REJETEE else Niveau.INFO,
             Affichage.AUCUN, f"/demandes/{demande.reference}/")
    return demande


def _creer_mariage(dm: DemandeMariage, date_effective=None) -> Mariage:
    # Nouveau contrôle à la validation : la situation a pu changer depuis le dépôt.
    decision = controler_situation_matrimoniale(dm.epoux, dm.epouse, dm.regime)
    if not decision.autorise:
        raise RegleMetierErreur("Validation impossible", decision.motif,
                                "Rejetez la demande en indiquant ce motif.", decision.regle)
    date_cel = date_effective or dm.date_celebration_prevue
    if date_cel > timezone.localdate():
        raise ErreurSaisie({"date_celebration_effective":
                            "Le mariage ne peut être validé qu'après sa célébration. Indiquez la date effective."})
    mariage = Mariage.objects.create(
        numero_mariage=prochaine_valeur("M"), epoux=dm.epoux, epouse=dm.epouse, regime=dm.regime,
        date_celebration=date_cel, lieu_celebration=dm.lieu_celebration,
    )
    dm.mariage = mariage
    dm.save(update_fields=["mariage"])
    return mariage


@transaction.atomic
def rendre_acte_disponible(agent: Utilisateur, demande: Demande) -> Acte:
    """Établit l'acte (PDF) et le met à disposition du citoyen (RG2)."""
    exiger_permission(agent, CodePermission.RENDRE_ACTE_DISPONIBLE)
    demande = Demande.objects.select_for_update().get(pk=demande.pk)
    if demande.statut != StatutDemande.VALIDEE:
        raise RegleMetierErreur("Acte non disponible",
                                "L'acte ne peut être rendu disponible que pour une demande validée.", regle="RG2")
    prefixe = "AN" if demande.type_acte == TypeActe.NAISSANCE else "AM"
    acte = Acte.objects.create(numero_acte=prochaine_valeur(prefixe), type_acte=demande.type_acte,
                               demande=demande, etabli_par=agent)
    from .pdf import generer_pdf_acte
    generer_pdf_acte(acte)
    acte.est_disponible = True
    acte.save(update_fields=["est_disponible", "fichier_pdf"])
    ancien = demande.statut
    demande.statut = StatutDemande.ACTE_DISPONIBLE
    demande.save(update_fields=["statut"])
    _historiser(demande, ancien, StatutDemande.ACTE_DISPONIBLE, agent, f"Acte {acte.numero_acte} établi.")
    journaliser(agent, "RENDRE_ACTE_DISPONIBLE", "Acte", acte.numero_acte, f"Demande {demande.reference}")
    destinataires = {demande.demandeur}
    for p in demande.personnes_concernees():
        if hasattr(p, "compte"):
            destinataires.add(p.compte)
    for u in destinataires:
        notifier(u, "Acte disponible", f"L'acte {acte.numero_acte} est disponible : vous pouvez le télécharger en PDF.",
                 Niveau.SUCCES, Affichage.AUCUN, f"/actes/{acte.numero_acte}/")
    return acte


# ---------------------------------------------------------------------------
# Confidentialité (BF6, RG2, RG3)
# ---------------------------------------------------------------------------
def peut_consulter_acte(utilisateur: Utilisateur, acte: Acte) -> bool:
    if utilisateur.est_agent and utilisateur.is_active:
        return True
    if not utilisateur.est_citoyen or utilisateur.personne_id is None:
        return False
    if not acte.est_disponible:  # RG2
        return False
    moi = utilisateur.personne
    demande = acte.demande.concrete()
    if isinstance(demande, DemandeNaissance):
        enfant = demande.enfant
        return enfant.pk == moi.pk or moi.est_parent_de(enfant)  # RG3 : parents autorisés
    return moi.pk in (demande.epoux_id, demande.epouse_id)


def actes_accessibles(utilisateur: Utilisateur):
    """Actes disponibles que le citoyen peut consulter : les siens et ceux de ses enfants."""
    from django.db.models import Q
    if not utilisateur.est_citoyen or utilisateur.personne_id is None:
        return Acte.objects.none()
    p = utilisateur.personne
    return Acte.objects.filter(est_disponible=True).filter(
        Q(demande__demandenaissance__enfant=p)
        | Q(demande__demandenaissance__enfant__pere=p)
        | Q(demande__demandenaissance__enfant__mere=p)
        | Q(demande__demandemariage__epoux=p)
        | Q(demande__demandemariage__epouse=p)
    ).select_related("demande").distinct()


def demandes_visibles(utilisateur: Utilisateur):
    if utilisateur.est_agent:
        return Demande.objects.all()
    if utilisateur.est_citoyen:
        return Demande.objects.filter(demandeur=utilisateur)
    return Demande.objects.none()
