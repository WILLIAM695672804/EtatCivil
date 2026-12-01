"""Pages web : accès selon le rôle et la permission (RG11)."""
from django.test import TestCase

from apps.comptes.models import CodePermission as P

from . import fabriques as f


class PagesTests(TestCase):
    def test_anonyme_redirige_vers_connexion(self):
        r = self.client.get("/accueil/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/connexion/", r["Location"])

    def test_pages_du_citoyen(self):
        self.client.force_login(f.citoyen())
        for url in ["/accueil/", "/demandes/", "/demandes/naissance/", "/demandes/mariage/", "/rendez-vous/",
                    "/actes/", "/situation-matrimoniale/", "/justificatifs/", "/profil/", "/notifications/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertRedirects(self.client.get("/agent/"), "/accueil/", fetch_redirect_response=False)

    def test_justificatifs_caches_sans_permission(self):
        self.client.force_login(f.agent(P.TRAITER_DEMANDES))
        lien_menu = '<span style="flex:1">Justificatifs</span>'
        self.assertNotContains(self.client.get("/agent/"), lien_menu)
        self.assertEqual(self.client.get("/agent/justificatifs/").status_code, 302)
        self.client.force_login(f.agent(P.VALIDER_JUSTIFICATIF))
        self.assertContains(self.client.get("/agent/"), lien_menu)
        self.assertEqual(self.client.get("/agent/justificatifs/").status_code, 200)

    def test_pages_admin(self):
        self.client.force_login(f.super_admin())
        for url in ["/administration/", "/administration/agents/", "/administration/journal/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
