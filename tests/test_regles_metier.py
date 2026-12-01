"""Tests des règles de gestion (couche services)."""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.comptes.exceptions import ErreurSaisie, RegleMetierErreur
from apps.comptes.models import CodePermission as P
from apps.comptes.services import generer_mot_de_passe, inscrire_citoyen
from apps.journal.models import EntreeJournal
from apps.registre import services
from apps.registre import services_justificatifs as sj
from apps.registre.models import (
    Demande, EtatMariage, Mariage, Personne, RegimeMatrimonial as R, Sexe, SituationMatrimoniale, StatutDemande,
    StatutJustificatif,
)

from . import fabriques as f


class MotDePasseTests(TestCase):
    def test_rg1_mot_de_passe_aleatoire_et_robuste(self):
        mdps = {generer_mot_de_passe() for _ in range(50)}
        self.assertEqual(len(mdps), 50)
        for m in mdps:
            self.assertEqual(len(m), 12)
            self.assertTrue(any(c.isupper() for c in m) and any(c.islower() for c in m) and any(c.isdigit() for c in m))

    def test_inscription_hache_le_mot_de_passe(self):
        u, mdp = inscrire_citoyen({
            "nom": "Ngono", "prenoms": "Marie", "sexe": "F", "date_naissance": timezone.localdate() - timedelta(days=9000),
            "lieu_naissance": "Yaoundé", "numero_cni": "123456789", "telephone": "677123456",
        })
        self.assertTrue(u.username.startswith("CIT-"))
        self.assertNotEqual(u.password, mdp)
        self.assertTrue(u.check_password(mdp))
        with self.assertRaises(ErreurSaisie):
            inscrire_citoyen({"nom": "Ngono", "prenoms": "Marie", "sexe": "F",
                              "date_naissance": u.personne.date_naissance, "lieu_naissance": "Yaoundé",
                              "numero_cni": "123456789", "telephone": "677123456"})


class ControleMatrimonialTests(TestCase):
    def test_rg6_femme_deja_mariee_refusee(self):
        h1, h2, femme = f.personne(), f.personne(), f.personne(Sexe.FEMININ)
        f.mariage(h1, femme)
        d = services.controler_situation_matrimoniale(h2, femme, R.POLYGAMIE)
        self.assertFalse(d.autorise)
        self.assertEqual(d.regle, "RG6")

    def test_rg5_homme_marie_en_monogamie_refuse(self):
        h, f1, f2 = f.personne(), f.personne(Sexe.FEMININ), f.personne(Sexe.FEMININ)
        f.mariage(h, f1, R.POLYGAMIE)
        d = services.controler_situation_matrimoniale(h, f2, R.MONOGAMIE)
        self.assertFalse(d.autorise)
        self.assertEqual(d.regle, "RG5")

    def test_rg5_mariage_monogame_en_cours_bloque_la_polygamie(self):
        h, f1, f2 = f.personne(), f.personne(Sexe.FEMININ), f.personne(Sexe.FEMININ)
        f.mariage(h, f1, R.MONOGAMIE)
        self.assertEqual(services.controler_situation_matrimoniale(h, f2, R.POLYGAMIE).regle, "RG5")

    def test_rg7_polygamie_limitee_a_quatre(self):
        h = f.personne()
        for _ in range(3):
            f.mariage(h, f.personne(Sexe.FEMININ))
        self.assertTrue(services.controler_situation_matrimoniale(h, f.personne(Sexe.FEMININ), R.POLYGAMIE).autorise)
        f.mariage(h, f.personne(Sexe.FEMININ))
        d = services.controler_situation_matrimoniale(h, f.personne(Sexe.FEMININ), R.POLYGAMIE)
        self.assertFalse(d.autorise)
        self.assertEqual(d.regle, "RG7")

    def test_mariage_dissous_ne_compte_plus(self):
        h, f1, f2 = f.personne(), f.personne(Sexe.FEMININ), f.personne(Sexe.FEMININ)
        f.mariage(h, f1, R.MONOGAMIE, etat=EtatMariage.DISSOUS_DIVORCE)
        self.assertTrue(services.controler_situation_matrimoniale(h, f2, R.MONOGAMIE).autorise)
        self.assertEqual(h.situation_matrimoniale, SituationMatrimoniale.DIVORCE)

    def test_sexes_et_personne_identique(self):
        h = f.personne()
        self.assertFalse(services.controler_situation_matrimoniale(h, h, R.MONOGAMIE).autorise)
        self.assertFalse(services.controler_situation_matrimoniale(h, f.personne(), R.MONOGAMIE).autorise)

    def test_demande_refusee_n_est_pas_creee(self):
        u = f.citoyen(Sexe.FEMININ)
        f.mariage(f.personne(), u.personne)
        nb_personnes = Personne.objects.count()
        futur = f.personne()
        with self.assertRaises(RegleMetierErreur) as ctx:
            services.creer_demande_mariage(u, {
                "epoux": f.saisie_personne(futur), "epouse": f.saisie_personne(u.personne),
                "regime": R.MONOGAMIE, "date_celebration_prevue": timezone.localdate() + timedelta(days=30),
            })
        self.assertIn("situation matrimoniale", ctx.exception.marche_a_suivre)
        self.assertEqual(Demande.objects.count(), 0)
        self.assertEqual(Personne.objects.count(), nb_personnes + 1)


class CycleDemandeTests(TestCase):
    def setUp(self):
        self.pere = f.citoyen(Sexe.MASCULIN)
        self.mere = f.personne(Sexe.FEMININ)
        self.agent = f.agent(P.TRAITER_DEMANDES, P.RENDRE_ACTE_DISPONIBLE)

    def _demande(self):
        return services.creer_demande_naissance(self.pere, {
            "enfant": {"nom": "Kom", "prenoms": "Léa", "sexe": "F",
                       "date_naissance": timezone.localdate() - timedelta(days=3), "lieu_naissance": "Douala"},
            "pere": {"id": self.pere.personne_id}, "mere": f.saisie_personne(self.mere),
            "declarant_lien": "PERE",
        })

    def test_reference_unique_et_format(self):
        r1, r2 = self._demande().reference, self._demande().reference
        annee = timezone.localdate().year
        self.assertRegex(r1, rf"^NAI-{annee}-\d{{6}}$")
        self.assertNotEqual(r1, r2)

    def test_cycle_complet_et_acces_rg3(self):
        d = self._demande()
        self.assertEqual(d.historique.count(), 1)
        for s in (StatutDemande.FORMALITES_A_FAIRE, StatutDemande.EN_VERIFICATION, StatutDemande.VALIDEE):
            services.changer_statut(self.agent, d, s)
        acte = services.rendre_acte_disponible(self.agent, d)
        d.refresh_from_db()
        self.assertEqual(d.statut, StatutDemande.ACTE_DISPONIBLE)
        self.assertTrue(acte.fichier_pdf.name.endswith(".pdf"))
        self.assertEqual(d.historique.count(), 5)
        # RG3 : le parent voit l'acte de son enfant, un autre citoyen non.
        self.assertTrue(services.peut_consulter_acte(self.pere, acte))
        self.assertIn(acte, services.actes_accessibles(self.pere))
        self.assertFalse(services.peut_consulter_acte(f.citoyen(), acte))
        # RG12 : chaque action d'agent est journalisée.
        self.assertEqual(EntreeJournal.objects.filter(auteur=self.agent).count(), 4)

    def test_transition_interdite(self):
        d = self._demande()
        with self.assertRaises(RegleMetierErreur):
            services.changer_statut(self.agent, d, StatutDemande.VALIDEE)

    def test_rg2_acte_seulement_apres_validation(self):
        with self.assertRaises(RegleMetierErreur):
            services.rendre_acte_disponible(self.agent, self._demande())

    def test_rejet_exige_un_motif(self):
        with self.assertRaises(ErreurSaisie):
            services.changer_statut(self.agent, self._demande(), StatutDemande.REJETEE, "")

    def test_rg11_agent_sans_permission(self):
        with self.assertRaises(RegleMetierErreur) as ctx:
            services.changer_statut(f.agent(), self._demande(), StatutDemande.EN_VERIFICATION)
        self.assertEqual(ctx.exception.regle, "RG11")


def fichier_pdf(nom="acte.pdf", contenu=b"%PDF-1.4 document de test"):
    from django.core.files.uploadedfile import SimpleUploadedFile
    return SimpleUploadedFile(nom, contenu, content_type="application/pdf")


class JustificatifTests(TestCase):
    """BF8 : dépôt par le citoyen, validation ou rejet par un agent autorisé (RG9, RG10, RG11)."""

    def setUp(self):
        self.agent = f.agent(P.VALIDER_JUSTIFICATIF)
        self.mari = f.citoyen(Sexe.MASCULIN)
        self.epouse1 = f.citoyen(Sexe.FEMININ)
        self.f2 = f.personne(Sexe.FEMININ)
        self.m1 = f.mariage(self.mari.personne, self.epouse1.personne)
        self.m2 = f.mariage(self.mari.personne, self.f2)
        self.hier = timezone.localdate() - timedelta(days=1)

    def deposer(self, type_j="DIVORCE", utilisateur=None, mariage=None, fichier=None):
        return sj.deposer_justificatif(utilisateur or self.epouse1, mariage or self.m1, type_j, self.hier,
                                       "REF-001", fichier or fichier_pdf())

    def test_rg10_divorce_valide(self):
        j = self.deposer("DIVORCE")
        self.assertEqual(j.statut, StatutJustificatif.EN_ATTENTE)
        self.assertNotIn("acte.pdf", j.fichier.name)  # stockage protégé : nom aléatoire
        sj.valider_justificatif(self.agent, j)
        self.m1.refresh_from_db()
        self.assertEqual(self.m1.etat, EtatMariage.DISSOUS_DIVORCE)
        self.assertEqual(self.epouse1.personne.situation_matrimoniale, SituationMatrimoniale.DIVORCE)
        self.assertEqual(self.mari.personne.nb_mariages_en_cours, 1)
        # Les deux anciens conjoints sont libérés : l'ex-épouse peut se remarier (RG6 levée).
        self.assertTrue(services.controler_situation_matrimoniale(f.personne(), self.epouse1.personne, R.MONOGAMIE).autorise)

    def test_rg9_deces_valide(self):
        j = self.deposer("DECES")  # l'épouse déclare le décès de son mari
        self.assertEqual(j.defunt, self.mari.personne)
        sj.valider_justificatif(self.agent, j)
        self.mari.refresh_from_db()
        self.assertFalse(self.mari.is_active)  # compte du défunt inactif, données conservées
        self.assertEqual(Mariage.objects.filter(etat=EtatMariage.DISSOUS_DECES).count(), 2)
        self.assertEqual(self.epouse1.personne.situation_matrimoniale, SituationMatrimoniale.VEUF)

    def test_rejet_motive(self):
        j = self.deposer()
        with self.assertRaises(ErreurSaisie):
            sj.rejeter_justificatif(self.agent, j, " ")
        sj.rejeter_justificatif(self.agent, j, "Document illisible")
        self.m1.refresh_from_db()
        self.assertEqual(self.m1.etat, EtatMariage.EN_COURS)
        self.assertEqual(EntreeJournal.objects.filter(action="REJETER_JUSTIFICATIF").count(), 1)

    def test_rg11_seul_un_agent_autorise_valide(self):
        j = self.deposer()
        with self.assertRaises(RegleMetierErreur) as ctx:
            sj.valider_justificatif(f.agent(P.TRAITER_DEMANDES), j)
        self.assertEqual(ctx.exception.regle, "RG11")

    def test_controle_des_fichiers(self):
        for fichier in (fichier_pdf("virus.exe"), fichier_pdf("faux.pdf", b"MZ binaire"),
                        fichier_pdf("gros.pdf", b"%PDF" + b"0" * (5 * 1024 * 1024))):
            with self.assertRaises(ErreurSaisie):
                self.deposer(fichier=fichier)

    def test_depot_reserve_aux_conjoints_et_unique(self):
        with self.assertRaises(RegleMetierErreur):
            self.deposer(utilisateur=f.citoyen())
        self.deposer()
        with self.assertRaises(RegleMetierErreur):
            self.deposer()

    def test_rg8_mariage_jamais_supprime(self):
        with self.assertRaises(ValidationError):
            self.m1.delete()


class JournalTests(TestCase):
    def test_rg12_entrees_immuables(self):
        from apps.journal.services import journaliser
        e = journaliser(f.agent(), "TEST", "Demande", "NAI-1")
        with self.assertRaises(ValidationError):
            e.save()
        with self.assertRaises(ValidationError):
            e.delete()
        with self.assertRaises(ValidationError):
            EntreeJournal.objects.all().delete()
        with self.assertRaises(ValidationError):
            EntreeJournal.objects.update(action="X")
