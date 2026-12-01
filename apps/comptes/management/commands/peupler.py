"""Données de démonstration : `python manage.py peupler`.

Crée un super administrateur, trois agents, deux citoyens, des créneaux et
quelques demandes à différents statuts. Tous les comptes de démonstration
ont le mot de passe `Demo#2026` (à ne jamais utiliser en production).
"""
from datetime import time, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.comptes.models import CodePermission as P, Permission, Role, Utilisateur
from apps.registre import services
from apps.registre.models import EtatMariage, Mariage, Personne, RegimeMatrimonial, StatutDemande
from apps.rendezvous.services import creer_creneaux

MDP = "Demo#2026"


class Command(BaseCommand):
    help = "Ajoute des données de démonstration (comptes, créneaux, demandes)."

    def _compte(self, username, role, **kw):
        perms = kw.pop("permissions", [])
        u, cree = Utilisateur.objects.get_or_create(username=username, defaults={"role": role, **kw})
        if cree:
            u.set_password(MDP)
            u.save()
        if perms:
            u.permissions_agent.set(Permission.objects.filter(code__in=perms))
        return u

    def _personne(self, cni, nom, prenoms, sexe, annees, **kw):
        p, _ = Personne.objects.get_or_create(numero_cni=cni, defaults=dict(
            nom=nom, prenoms=prenoms, sexe=sexe, lieu_naissance=kw.pop("lieu", "Douala"),
            date_naissance=timezone.localdate() - timedelta(days=365 * annees + 40), **kw))
        return p

    @transaction.atomic
    def handle(self, *args, **options):
        if Utilisateur.objects.filter(username="ADM-0001").exists():
            self.stdout.write(self.style.WARNING("Données de démonstration déjà présentes."))
            return
        admin = self._compte("ADM-0001", Role.SUPER_ADMIN, first_name="Super", last_name="ADMIN", is_staff=True, is_superuser=True)
        complet = [P.TRAITER_DEMANDES, P.RENDRE_ACTE_DISPONIBLE, P.GERER_RENDEZVOUS, P.VALIDER_JUSTIFICATIF]
        a1 = self._compte("AGT-0001", Role.AGENT, first_name="Aymric", last_name="TADIE", cree_par=admin, permissions=complet)
        self._compte("AGT-0002", Role.AGENT, first_name="Awa", last_name="BELLO", cree_par=admin,
                     permissions=[P.TRAITER_DEMANDES, P.GERER_RENDEZVOUS])
        self._compte("AGT-0003", Role.AGENT, first_name="Paul", last_name="ETOA", cree_par=admin, permissions=[])

        p_jean = self._personne("100200300", "KOM", "Jean Fondjo", "M", 34, profession="Ingénieur")
        p_marie = self._personne("100200301", "NLEND", "Marie", "F", 31, profession="Comptable")
        p_ama = self._personne("100200302", "SIDJE", "Ama", "F", 29)
        jean = self._compte("CIT-10001", Role.CITOYEN, personne=p_jean, first_name=p_jean.prenoms, last_name=p_jean.nom, telephone="677000001")
        marie = self._compte("CIT-10002", Role.CITOYEN, personne=p_marie, first_name=p_marie.prenoms, last_name=p_marie.nom, telephone="699000002")

        # Jean et Marie sont mariés (polygamie) depuis 2019.
        Mariage.objects.get_or_create(numero_mariage="M-2019-000042", defaults=dict(
            epoux=p_jean, epouse=p_marie, regime=RegimeMatrimonial.POLYGAMIE,
            date_celebration=timezone.localdate().replace(year=2019, month=8, day=17),
            lieu_celebration=settings.ETATCIVIL["CENTRE_PAR_DEFAUT"], etat=EtatMariage.EN_COURS))

        centre = settings.ETATCIVIL["CENTRE_PAR_DEFAUT"]
        for j in range(1, 11):
            jour = timezone.localdate() + timedelta(days=j)
            if jour.weekday() < 5:
                creer_creneaux(a1, jour, time(8, 0), time(12, 0), 30, 4, centre)

        enfant = lambda prenom, sexe, jours: {"nom": "KOM", "prenoms": prenom, "sexe": sexe,
                                             "date_naissance": timezone.localdate() - timedelta(days=jours), "lieu_naissance": "Hôpital Laquintinie, Douala"}
        mere = {"id": p_marie.pk}
        d1 = services.creer_demande_naissance(jean, {"enfant": enfant("Léa", "F", 6), "pere": {"id": p_jean.pk}, "mere": mere, "declarant_lien": "PERE"})
        d2 = services.creer_demande_naissance(jean, {"enfant": enfant("Samuel", "M", 400), "pere": {"id": p_jean.pk}, "mere": mere, "declarant_lien": "PERE"})
        d3 = services.creer_demande_naissance(marie, {"enfant": enfant("Grâce", "F", 900), "pere": {"id": p_jean.pk}, "mere": {"id": p_marie.pk}, "declarant_lien": "MERE"})
        services.changer_statut(a1, d2, StatutDemande.FORMALITES_A_FAIRE, "Merci d'apporter le certificat d'accouchement.")
        for s in (StatutDemande.EN_VERIFICATION, StatutDemande.VALIDEE):
            services.changer_statut(a1, d3, s)
        services.rendre_acte_disponible(a1, d3)
        # Marie dépose le jugement de divorce de son mariage avec Jean : à traiter par AGT-0001 (BF8).
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.registre.services_justificatifs import deposer_justificatif
        from reportlab.pdfgen import canvas
        from io import BytesIO
        tampon = BytesIO()
        c = canvas.Canvas(tampon)
        c.drawString(72, 750, "TRIBUNAL DE GRANDE INSTANCE DU WOURI - Jugement de divorce n° TGI-2026-0318 (document fictif)")
        c.save()
        mariage_jm = Mariage.objects.get(numero_mariage="M-2019-000042")
        deposer_justificatif(marie, mariage_jm, "DIVORCE", timezone.localdate() - timedelta(days=12), "TGI-2026-0318",
                             SimpleUploadedFile("jugement_divorce.pdf", tampon.getvalue(), content_type="application/pdf"))
        services.creer_demande_mariage(jean, {
            "epoux": {"id": p_jean.pk}, "epouse": {"id": p_ama.pk}, "regime": RegimeMatrimonial.POLYGAMIE,
            "date_celebration_prevue": timezone.localdate() + timedelta(days=45), "lieu_celebration": centre})

        self.stdout.write(self.style.SUCCESS(
            f"Données créées. Mot de passe de tous les comptes de démonstration : {MDP}\n"
            "  ADM-0001  super administrateur\n"
            "  AGT-0001  agent (toutes les permissions)\n"
            "  AGT-0002  agent (demandes et rendez-vous)\n"
            "  AGT-0003  agent (aucune permission)\n"
            "  CIT-10001 Jean KOM (marié à Marie, 3 demandes)\n"
            "  CIT-10002 Marie NLEND (un acte disponible, un justificatif de divorce en attente)"))
