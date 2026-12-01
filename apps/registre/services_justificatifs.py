"""Justificatifs de décès et de divorce (BF8) : dépôt par le citoyen, validation ou rejet par un agent autorisé.

Règles appliquées :
- RG9 : justificatif de décès validé → compte du défunt inactif, mariage dissous par décès, conjoint survivant libéré ;
- RG10 : justificatif de divorce validé → mariage dissous par divorce, les deux anciens conjoints sont libérés ;
- RG11 : seuls les agents ayant la permission VALIDER_JUSTIFICATIF traitent les justificatifs ;
- RG8 : le mariage n'est jamais supprimé, seul son état change.
Besoin non fonctionnel : contrôle des fichiers (types, taille) et stockage protégé (nom aléatoire, accès contrôlé).
"""
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from apps.comptes.exceptions import ErreurSaisie, RegleMetierErreur
from apps.comptes.models import CodePermission, Utilisateur
from apps.journal.services import journaliser
from apps.notifications.models import Affichage, Niveau
from apps.notifications.services import notifier

from .models import EtatMariage, Justificatif, Mariage, Personne, StatutJustificatif, TypeJustificatif
from .services import exiger_permission

TAILLE_MAX = 5 * 1024 * 1024  # 5 Mo
# Extension autorisée → signatures (premiers octets) acceptées
SIGNATURES = {
    ".pdf": (b"%PDF",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
}


def verifier_fichier(fichier) -> None:
    """Refuse les fichiers d'un type non autorisé, trop lourds ou dont le contenu ne correspond pas à l'extension."""
    if fichier is None:
        raise ErreurSaisie({"fichier": "Joignez le document scanné."})
    extension = Path(fichier.name).suffix.lower()
    if extension not in SIGNATURES:
        raise ErreurSaisie({"fichier": "Format non accepté : envoyez un fichier PDF, JPG ou PNG."})
    if fichier.size > TAILLE_MAX:
        raise ErreurSaisie({"fichier": f"Le fichier fait {fichier.size / 1048576:.1f} Mo : la taille maximale est de 5 Mo."})
    if fichier.size == 0:
        raise ErreurSaisie({"fichier": "Le fichier est vide."})
    entete = fichier.read(8)
    fichier.seek(0)
    if not any(entete.startswith(sig) for sig in SIGNATURES[extension]):
        raise ErreurSaisie({"fichier": "Le contenu du fichier ne correspond pas à son format. Scannez de nouveau le document."})


@transaction.atomic
def deposer_justificatif(utilisateur: Utilisateur, mariage: Mariage, type_justificatif: str, date_evenement,
                         reference_document: str, fichier) -> Justificatif:
    if not utilisateur.est_citoyen or utilisateur.personne_id is None:
        raise RegleMetierErreur("Accès refusé", "Seul un citoyen dépose un justificatif.", code_http=403)
    moi = utilisateur.personne
    if moi.pk not in (mariage.epoux_id, mariage.epouse_id):
        raise RegleMetierErreur("Accès refusé", "Vous ne pouvez déposer un justificatif que pour l'un de vos mariages.",
                                regle="RG3", code_http=403)
    if mariage.etat != EtatMariage.EN_COURS:
        raise RegleMetierErreur("Mariage déjà dissous", f"Le mariage {mariage.numero_mariage} n'est plus en cours.", regle="RG8")
    if mariage.justificatifs.filter(statut=StatutJustificatif.EN_ATTENTE).exists():
        raise RegleMetierErreur("Justificatif déjà déposé",
                                "Un justificatif est déjà en attente de traitement pour ce mariage.",
                                "Attendez la décision de l'agent : vous serez notifié.")
    if type_justificatif not in TypeJustificatif.values:
        raise ErreurSaisie({"type_justificatif": "Choisissez décès ou divorce."})
    if date_evenement > timezone.localdate():
        raise ErreurSaisie({"date_evenement": "La date ne peut pas être dans le futur."})
    if date_evenement < mariage.date_celebration:
        raise ErreurSaisie({"date_evenement": "La date doit être postérieure à la célébration du mariage."})
    if not reference_document.strip():
        raise ErreurSaisie({"reference_document": "Saisissez la référence du document (numéro de l'acte ou du jugement)."})
    verifier_fichier(fichier)

    # Un citoyen déclare le décès de son conjoint : le défunt est donc l'autre conjoint.
    defunt = mariage.conjoint_de(moi) if type_justificatif == TypeJustificatif.DECES else None
    justificatif = Justificatif.objects.create(
        mariage=mariage, type_justificatif=type_justificatif, defunt=defunt, date_evenement=date_evenement,
        reference_document=reference_document.strip(), fichier=fichier, nom_fichier=Path(fichier.name).name[:150],
        deposant=utilisateur,
    )
    notifier(utilisateur, "Justificatif déposé",
             f"Votre justificatif de {justificatif.get_type_justificatif_display().lower()} pour le mariage "
             f"{mariage.numero_mariage} sera examiné par un agent autorisé.",
             Niveau.SUCCES, Affichage.TOAST, "/justificatifs/")
    return justificatif


def _dissoudre(agent: Utilisateur, justificatif: Justificatif) -> list[Mariage]:
    """Applique RG9 ou RG10 et renvoie les mariages dissous."""
    j = justificatif
    if j.type_justificatif == TypeJustificatif.DIVORCE:
        mariages, etat = [j.mariage], EtatMariage.DISSOUS_DIVORCE
    else:
        defunt: Personne = j.defunt
        # RG9 : le défunt ne peut plus être engagé dans aucun mariage ; tous ses mariages en cours sont dissous.
        mariages, etat = list(defunt.mariages_en_cours().select_for_update()), EtatMariage.DISSOUS_DECES
        defunt.est_decede = True
        defunt.date_deces = j.date_evenement
        defunt.save(update_fields=["est_decede", "date_deces"])
        compte = getattr(defunt, "compte", None)
        if compte is not None and compte.is_active:
            compte.desactiver()  # RG9 : compte inactif, données conservées
    for m in mariages:
        Mariage.objects.filter(pk=m.pk).update(
            etat=etat, date_dissolution=j.date_evenement,
            reference_justificatif=j.reference_document, dissolution_enregistree_par=agent,
        )
        m.refresh_from_db()
    return mariages


@transaction.atomic
def valider_justificatif(agent: Utilisateur, justificatif: Justificatif) -> Justificatif:
    exiger_permission(agent, CodePermission.VALIDER_JUSTIFICATIF)  # RG11
    j = Justificatif.objects.select_for_update().select_related("mariage", "defunt").get(pk=justificatif.pk)
    if j.statut != StatutJustificatif.EN_ATTENTE:
        raise RegleMetierErreur("Justificatif déjà traité", f"Ce justificatif est déjà « {j.get_statut_display()} ».")
    if j.mariage.etat != EtatMariage.EN_COURS:
        raise RegleMetierErreur("Mariage déjà dissous", f"Le mariage {j.mariage.numero_mariage} n'est plus en cours.",
                                "Rejetez ce justificatif en indiquant ce motif.", "RG8")
    mariages = _dissoudre(agent, j)
    j.statut = StatutJustificatif.VALIDE
    j.agent_traitant = agent
    j.date_traitement = timezone.now()
    j.save(update_fields=["statut", "agent_traitant", "date_traitement"])
    etat = mariages[0].get_etat_display() if mariages else ""
    journaliser(agent, "VALIDER_JUSTIFICATIF", "Justificatif", j.reference_document,
                f"{j.get_type_justificatif_display()} ; mariage(s) {', '.join(m.numero_mariage for m in mariages)} : {etat}"
                + (f" ; défunt {j.defunt.nom_complet}, compte désactivé" if j.defunt else ""))
    notifier(j.deposant, "Justificatif validé",
             f"Votre justificatif a été validé : le mariage {j.mariage.numero_mariage} est « {etat} ».",
             Niveau.SUCCES, Affichage.AUCUN, "/situation-matrimoniale/")
    for m in mariages:
        for p in (m.epoux, m.epouse):
            compte = getattr(p, "compte", None)
            if compte is not None and compte.is_active and compte != j.deposant:
                notifier(compte, "Situation matrimoniale mise à jour",
                         f"Le mariage {m.numero_mariage} est enregistré comme « {m.get_etat_display()} ».",
                         Niveau.INFO, Affichage.AUCUN, "/situation-matrimoniale/")
    return j


@transaction.atomic
def rejeter_justificatif(agent: Utilisateur, justificatif: Justificatif, motif: str) -> Justificatif:
    exiger_permission(agent, CodePermission.VALIDER_JUSTIFICATIF)  # RG11
    j = Justificatif.objects.select_for_update().get(pk=justificatif.pk)
    if j.statut != StatutJustificatif.EN_ATTENTE:
        raise RegleMetierErreur("Justificatif déjà traité", f"Ce justificatif est déjà « {j.get_statut_display()} ».")
    if not motif.strip():
        raise ErreurSaisie({"motif": "Indiquez le motif du rejet : il sera communiqué au citoyen."})
    j.statut = StatutJustificatif.REJETE
    j.motif_rejet = motif.strip()
    j.agent_traitant = agent
    j.date_traitement = timezone.now()
    j.save(update_fields=["statut", "motif_rejet", "agent_traitant", "date_traitement"])
    journaliser(agent, "REJETER_JUSTIFICATIF", "Justificatif", j.reference_document, f"Motif : {j.motif_rejet}")
    notifier(j.deposant, "Justificatif rejeté",
             f"Votre justificatif pour le mariage {j.mariage.numero_mariage} a été rejeté. Motif : {j.motif_rejet}",
             Niveau.ERREUR, Affichage.AUCUN, "/justificatifs/")
    return j


def peut_consulter_justificatif(utilisateur: Utilisateur, justificatif: Justificatif) -> bool:
    if utilisateur.est_citoyen:
        return justificatif.deposant_id == utilisateur.pk
    return utilisateur.a_permission(CodePermission.VALIDER_JUSTIFICATIF)


def justificatifs_visibles(utilisateur: Utilisateur):
    qs = Justificatif.objects.select_related("mariage__epoux", "mariage__epouse", "defunt", "deposant", "agent_traitant")
    if utilisateur.est_citoyen:
        return qs.filter(deposant=utilisateur)
    if utilisateur.a_permission(CodePermission.VALIDER_JUSTIFICATIF):
        return qs
    return qs.none()
