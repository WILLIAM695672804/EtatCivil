"""Prise et gestion des rendez-vous (BF4)."""
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from apps.comptes.exceptions import ErreurSaisie, RegleMetierErreur
from apps.comptes.models import CodePermission
from apps.journal.services import journaliser
from apps.notifications.models import Affichage, Niveau
from apps.notifications.services import notifier
from apps.registre.models import StatutDemande
from apps.registre.services import exiger_permission

from .models import STATUTS_ACTIFS, Creneau, RendezVous, StatutRdv

STATUTS_DEMANDE_RDV = {StatutDemande.ENREGISTREE, StatutDemande.FORMALITES_A_FAIRE, StatutDemande.EN_VERIFICATION}


def creneaux_disponibles(date_debut=None, date_fin=None):
    aujourd_hui = timezone.localdate()
    qs = Creneau.objects.filter(date__gte=max(date_debut or aujourd_hui, aujourd_hui))
    if date_fin:
        qs = qs.filter(date__lte=date_fin)
    return [c for c in qs.prefetch_related("rendezvous") if c.places_restantes > 0]


@transaction.atomic
def prendre_rendez_vous(utilisateur, demande, creneau: Creneau) -> RendezVous:
    if demande.demandeur_id != utilisateur.pk:
        raise RegleMetierErreur("Accès refusé", "Cette demande n'est pas la vôtre.", code_http=403)
    if demande.statut not in STATUTS_DEMANDE_RDV:
        raise RegleMetierErreur("Rendez-vous inutile",
                                f"La demande {demande.reference} est « {demande.get_statut_display()} » : "
                                "aucun rendez-vous n'est nécessaire.")
    if demande.rendezvous.filter(statut__in=STATUTS_ACTIFS).exists():
        raise RegleMetierErreur("Rendez-vous déjà pris",
                                "Cette demande a déjà un rendez-vous à venir.",
                                "Annulez-le d'abord si vous souhaitez changer de date.")
    creneau = Creneau.objects.select_for_update().get(pk=creneau.pk)
    if creneau.date < timezone.localdate():
        raise ErreurSaisie({"creneau": "Ce créneau est passé. Choisissez une autre date."})
    if creneau.places_restantes <= 0:
        raise RegleMetierErreur("Créneau complet", "Il ne reste plus de place sur ce créneau.",
                                "Choisissez un autre créneau.")
    rdv = RendezVous.objects.create(demande=demande, creneau=creneau)
    notifier(utilisateur, "Rendez-vous enregistré",
             f"Rendez-vous le {creneau.date:%d/%m/%Y} à {creneau.heure_debut:%H:%M} ({creneau.centre}) "
             f"pour la demande {demande.reference}.",
             Niveau.SUCCES, Affichage.TOAST, "/rendez-vous/")
    return rdv


def annuler_rendez_vous(utilisateur, rdv: RendezVous) -> RendezVous:
    est_proprietaire = rdv.demande.demandeur_id == utilisateur.pk
    if not est_proprietaire:
        exiger_permission(utilisateur, CodePermission.GERER_RENDEZVOUS)
    if rdv.statut not in STATUTS_ACTIFS:
        raise RegleMetierErreur("Annulation impossible", "Ce rendez-vous n'est plus actif.")
    rdv.statut = StatutRdv.ANNULE
    rdv.save(update_fields=["statut"])
    if not est_proprietaire:
        journaliser(utilisateur, "ANNULER_RDV", "RendezVous", rdv.demande.reference, str(rdv.creneau))
        notifier(rdv.demande.demandeur, "Rendez-vous annulé",
                 f"Votre rendez-vous du {rdv.creneau.date:%d/%m/%Y} a été annulé par le service. Reprenez rendez-vous.",
                 Niveau.ALERTE, Affichage.AUCUN, "/rendez-vous/")
    return rdv


def changer_statut_rdv(agent, rdv: RendezVous, statut: str) -> RendezVous:
    exiger_permission(agent, CodePermission.GERER_RENDEZVOUS)
    if statut not in {StatutRdv.CONFIRME, StatutRdv.HONORE, StatutRdv.ANNULE}:
        raise ErreurSaisie({"statut": "Statut inconnu."})
    if statut == StatutRdv.ANNULE:
        return annuler_rendez_vous(agent, rdv)
    rdv.statut = statut
    rdv.save(update_fields=["statut"])
    journaliser(agent, "CHANGER_STATUT_RDV", "RendezVous", rdv.demande.reference, statut)
    if statut == StatutRdv.CONFIRME:
        notifier(rdv.demande.demandeur, "Rendez-vous confirmé",
                 f"Votre rendez-vous du {rdv.creneau.date:%d/%m/%Y} à {rdv.creneau.heure_debut:%H:%M} est confirmé.",
                 Niveau.SUCCES, Affichage.AUCUN, "/rendez-vous/")
    return rdv


@transaction.atomic
def creer_creneaux(agent, date, heure_debut, heure_fin, duree_minutes: int, capacite: int, centre: str) -> list[Creneau]:
    """Découpe une plage horaire en créneaux de `duree_minutes` (organisation des disponibilités)."""
    exiger_permission(agent, CodePermission.GERER_RENDEZVOUS)
    if date < timezone.localdate():
        raise ErreurSaisie({"date": "La date doit être aujourd'hui ou plus tard."})
    if heure_fin <= heure_debut:
        raise ErreurSaisie({"heure_fin": "L'heure de fin doit être après l'heure de début."})
    if duree_minutes < 10:
        raise ErreurSaisie({"duree_minutes": "Durée minimale : 10 minutes."})
    debut = datetime.combine(date, heure_debut)
    fin = datetime.combine(date, heure_fin)
    crees = []
    while debut + timedelta(minutes=duree_minutes) <= fin:
        suivant = debut + timedelta(minutes=duree_minutes)
        c, cree = Creneau.objects.get_or_create(
            date=date, heure_debut=debut.time(), centre=centre,
            defaults={"heure_fin": suivant.time(), "capacite": capacite, "cree_par": agent},
        )
        if cree:
            crees.append(c)
        debut = suivant
    journaliser(agent, "CREER_CRENEAUX", "Creneau", f"{date:%d/%m/%Y}",
                f"{len(crees)} créneau(x) de {duree_minutes} min, {capacite} place(s), {centre}")
    return crees
