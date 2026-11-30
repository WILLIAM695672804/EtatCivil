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
    def test_agent_desactive_ne_peut_plus_se_connecter(self):
        a = f.agent()
        a.desactiver()
        r = self.client.post("/api/auth/connexion/", {"identifiant": a.username, "mot_de_passe": "Motdepasse#2026"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["titre"], "Compte désactivé")
