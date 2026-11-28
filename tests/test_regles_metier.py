"""Tests des règles de gestion (couche services)."""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.comptes.exceptions import ErreurSaisie, RegleMetierErreur
from apps.comptes.models import CodePermission as P
from apps.comptes.services import generer_mot_de_passe, inscrire_citoyen
from apps.journal.models import EntreeJournal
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


