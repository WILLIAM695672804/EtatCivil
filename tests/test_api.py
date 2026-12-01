"""Tests de l'API REST : parcours citoyen, agent et super administrateur."""
from datetime import time, timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.comptes.models import CodePermission as P
from apps.registre.models import Sexe

from . import fabriques as f


class ParcoursApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def _connecter(self, u):
        self.client.force_authenticate(u)

    def test_inscription_puis_connexion(self):
        r = self.client.post("/api/auth/inscription/", {
            "nom": "Nlend", "prenoms": "Marthy", "sexe": "F", "date_naissance": "12/03/1998",
            "lieu_naissance": "Douala", "numero_cni": "112233445", "telephone": "6 77 12 34 56",
            "email": "marthy@example.com",
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        ident, mdp = r.data["identifiant"], r.data["mot_de_passe"]
        r = self.client.post("/api/auth/connexion/", {"identifiant": ident.lower(), "mot_de_passe": mdp}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["utilisateur"]["role"], "CITOYEN")

    def test_erreurs_de_saisie_par_champ(self):
        r = self.client.post("/api/auth/inscription/", {"nom": "", "numero_cni": "AB12"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["type"], "saisie")
        self.assertIn("numero_cni", r.data["champs"])
        self.assertIn("prenoms", r.data["champs"])

    def test_mauvais_mot_de_passe(self):
        u = f.citoyen()
        r = self.client.post("/api/auth/connexion/", {"identifiant": u.username, "mot_de_passe": "faux"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("mot_de_passe", r.data["champs"])

    def test_refus_mariage_renvoye_en_modale(self):
        femme = f.citoyen(Sexe.FEMININ)
        f.mariage(f.personne(), femme.personne)
        self._connecter(femme)
        r = self.client.post("/api/demandes/mariage/", {
            "epoux": f.saisie_personne(f.personne()), "epouse": {"id": femme.personne_id, **f.saisie_personne(femme.personne)},
            "regime": "MONOGAMIE", "date_celebration_prevue": (timezone.localdate() + timedelta(days=20)).isoformat(),
        }, format="json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["type"], "regle_metier")
        self.assertEqual(r.data["regle"], "RG6")
        self.assertTrue(r.data["marche_a_suivre"])

    def test_parcours_complet_naissance_rdv_acte_pdf(self):
        pere = f.citoyen(Sexe.MASCULIN)
        agent = f.agent(P.TRAITER_DEMANDES, P.RENDRE_ACTE_DISPONIBLE, P.GERER_RENDEZVOUS)
        # L'agent ouvre des créneaux
        self._connecter(agent)
        demain = timezone.localdate() + timedelta(days=1)
        r = self.client.post("/api/creneaux/generer/", {"date": demain.isoformat(), "heure_debut": "08:00",
                                                         "heure_fin": "10:00", "duree_minutes": 30, "capacite": 1}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(len(r.data), 4)
        creneau = r.data[0]["id"]
        # Le citoyen dépose une demande et prend rendez-vous
        self._connecter(pere)
        r = self.client.post("/api/demandes/naissance/", {
            "enfant": {"nom": "Sidje", "prenoms": "Paul", "sexe": "M",
                       "date_naissance": (timezone.localdate() - timedelta(days=2)).isoformat(), "lieu_naissance": "Douala"},
            "pere": {"id": pere.personne_id, **f.saisie_personne(pere.personne)},
            "mere": f.saisie_personne(f.personne(Sexe.FEMININ)),
            "declarant_lien": "PERE",
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        ref = r.data["reference"]
        r = self.client.post("/api/rendez-vous/", {"reference_demande": ref, "creneau": creneau}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        # Créneau complet pour un autre citoyen
        autre = f.citoyen()
        self._connecter(autre)
        self.assertEqual(self.client.get(f"/api/demandes/{ref}/").status_code, 404)  # confidentialité
        # L'agent traite
        self._connecter(agent)
        self.assertEqual(self.client.get(f"/api/demandes/?q={ref[-6:]}").data["count"], 1)
        for s in ("EN_VERIFICATION", "VALIDEE"):
            r = self.client.post(f"/api/demandes/{ref}/statut/", {"statut": s}, format="json")
            self.assertEqual(r.status_code, 200, r.data)
        r = self.client.post(f"/api/demandes/{ref}/acte/")
        self.assertEqual(r.status_code, 201, r.data)
        numero = r.data["numero_acte"]
        # Le citoyen télécharge
        self._connecter(pere)
        self.assertEqual(len(self.client.get("/api/actes/").data), 1)
        r = self.client.get(f"/api/actes/{numero}/pdf/?telecharger=1")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(b"".join(r.streaming_content).startswith(b"%PDF"))
        # Un tiers ne peut pas
        self._connecter(autre)
        self.assertEqual(self.client.get(f"/api/actes/{numero}/pdf/").status_code, 403)
        # Notifications
        self._connecter(pere)
        self.assertGreaterEqual(self.client.get("/api/notifications/compteur/").data["non_lues"], 3)

    def test_roles_cloisonnes(self):
        self._connecter(f.citoyen())
        self.assertEqual(self.client.get("/api/admin/agents/").status_code, 403)
        self.assertEqual(self.client.post("/api/demandes/X/statut/", {"statut": "VALIDEE"}).status_code, 403)

    def test_super_admin_gere_les_agents_et_lit_le_journal(self):
        admin = f.super_admin()
        self._connecter(admin)
        r = self.client.post("/api/admin/agents/", {"nom": "Kom", "prenoms": "Fondjo",
                                                    "permissions": ["TRAITER_DEMANDES"]}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertRegex(r.data["agent"]["identifiant"], r"^AGT-\d{4}$")
        pk = r.data["agent"]["id"]
        r = self.client.put(f"/api/admin/agents/{pk}/permissions/",
                            {"permissions": ["TRAITER_DEMANDES", "VALIDER_JUSTIFICATIF"]}, format="json")
        self.assertEqual(sorted(r.data["permissions"]), ["TRAITER_DEMANDES", "VALIDER_JUSTIFICATIF"])
        r = self.client.post(f"/api/admin/agents/{pk}/statut/", {"actif": False}, format="json")
        self.assertEqual(r.data["statut_compte"], "DESACTIVE")
        # Le journal des agents ne contient pas les actions de l'administrateur
        self.assertEqual(self.client.get("/api/admin/journal/").data["count"], 0)
        a = f.agent(P.GERER_RENDEZVOUS)
        self._connecter(a)
        self.client.post("/api/creneaux/generer/", {"date": (timezone.localdate() + timedelta(days=2)).isoformat(),
                                                     "heure_debut": "09:00", "heure_fin": "09:30"}, format="json")
        self._connecter(admin)
        self.assertEqual(self.client.get("/api/admin/journal/").data["count"], 1)
        # Journal de ses propres actions : création, permissions, désactivation (BF9)
        actions = [e["action"] for e in self.client.get("/api/admin/journal/mes-actions/").data["results"]]
        self.assertEqual(actions, ["DESACTIVER_AGENT", "MODIFIER_PERMISSIONS", "CREER_AGENT"])
        self._connecter(f.agent())
        self.assertEqual(self.client.get("/api/admin/journal/mes-actions/").status_code, 403)

    def test_justificatif_depot_et_validation_par_api(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        epouse = f.citoyen(Sexe.FEMININ)
        m = f.mariage(f.personne(), epouse.personne)
        self._connecter(epouse)
        r = self.client.post("/api/justificatifs/", {
            "mariage": m.pk, "type_justificatif": "DIVORCE", "date_evenement": (timezone.localdate() - timedelta(days=3)).isoformat(),
            "reference_document": "TGI-2026-12", "fichier": SimpleUploadedFile("jugement.png", b"\x89PNG\r\n\x1a\nIMAGE", "image/png"),
        }, format="multipart")
        self.assertEqual(r.status_code, 201, r.data)
        pk = r.data["id"]
        self.assertEqual(self.client.get(f"/api/justificatifs/{pk}/fichier/")["Content-Type"], "image/png")
        self.assertEqual(self.client.post(f"/api/justificatifs/{pk}/valider/").status_code, 403)  # RG11
        # Un autre citoyen ne voit pas le document (stockage protégé)
        self._connecter(f.citoyen())
        self.assertEqual(self.client.get(f"/api/justificatifs/{pk}/fichier/").status_code, 404)
        # Agent sans permission : refusé ; agent autorisé : valide
        self._connecter(f.agent(P.TRAITER_DEMANDES))
        self.assertEqual(self.client.get("/api/justificatifs/").status_code, 403)
        self._connecter(f.agent(P.VALIDER_JUSTIFICATIF))
        self.assertEqual(len(self.client.get("/api/justificatifs/?statut=EN_ATTENTE").data), 1)
        r = self.client.post(f"/api/justificatifs/{pk}/valider/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["mariage"]["etat"], "DISSOUS_DIVORCE")

    def test_agent_desactive_ne_peut_plus_se_connecter(self):
        a = f.agent()
        a.desactiver()
        r = self.client.post("/api/auth/connexion/", {"identifiant": a.username, "mot_de_passe": "Motdepasse#2026"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["titre"], "Compte désactivé")
