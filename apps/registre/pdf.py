"""Génération du PDF d'un acte (BF6) avec ReportLab."""
from io import BytesIO

from django.core.files.base import ContentFile
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

from .models import Acte, DemandeNaissance

VIOLET = colors.HexColor("#4918c8")
GRIS = colors.HexColor("#57556a")


def _date(d) -> str:
    return d.strftime("%d/%m/%Y") if d else "—"


def _lignes_naissance(dn: DemandeNaissance) -> list[tuple[str, str]]:
    e = dn.enfant
    lignes = [
        ("Nom", e.nom), ("Prénoms", e.prenoms), ("Sexe", e.get_sexe_display()),
        ("Né(e) le", _date(e.date_naissance) + (f" à {e.heure_naissance:%H:%M}" if e.heure_naissance else "")),
        ("À", e.lieu_naissance), ("Nationalité", e.nationalite),
    ]
    for titre, p in (("Père", e.pere), ("Mère", e.mere)):
        if p:
            lignes.append((titre, f"{p.prenoms} {p.nom}, né(e) le {_date(p.date_naissance)} à {p.lieu_naissance}"
                           + (f", {p.profession}" if p.profession else "")))
        else:
            lignes.append((titre, "—"))
    lignes.append(("Centre d'état civil", dn.centre_etat_civil))
    return lignes


def _lignes_mariage(dm) -> list[tuple[str, str]]:
    m = dm.mariage
    lignes = [
        ("Numéro du mariage", m.numero_mariage if m else "—"),
        ("Célébré le", _date(m.date_celebration if m else dm.date_celebration_prevue)),
        ("À", m.lieu_celebration if m else dm.lieu_celebration),
        ("Régime", dm.get_regime_display()),
    ]
    for titre, p in (("Époux", dm.epoux), ("Épouse", dm.epouse)):
        lignes.append((titre, f"{p.prenoms} {p.nom}, né(e) le {_date(p.date_naissance)} à {p.lieu_naissance}"))
        if p.numero_cni:
            lignes.append((f"CNI {titre.lower()}", p.numero_cni))
    return lignes


def generer_pdf_acte(acte: Acte) -> None:
    tampon = BytesIO()
    c = canvas.Canvas(tampon, pagesize=A4)
    largeur, hauteur = A4
    c.setTitle(f"Acte {acte.numero_acte}")

    c.setFillColor(VIOLET)
    c.rect(0, hauteur - 3.2 * cm, largeur, 3.2 * cm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(2 * cm, hauteur - 1.3 * cm, "RÉPUBLIQUE DU CAMEROUN")
    c.setFont("Helvetica", 9)
    c.drawString(2 * cm, hauteur - 1.8 * cm, "Paix – Travail – Patrie")
    c.setFont("Helvetica-Bold", 16)
    titre = "ACTE DE NAISSANCE" if acte.type_acte == "NAISSANCE" else "ACTE DE MARIAGE"
    c.drawRightString(largeur - 2 * cm, hauteur - 1.5 * cm, titre)
    c.setFont("Helvetica", 10)
    c.drawRightString(largeur - 2 * cm, hauteur - 2.2 * cm, f"N° {acte.numero_acte}")

    demande = acte.demande.concrete()
    lignes = _lignes_naissance(demande) if isinstance(demande, DemandeNaissance) else _lignes_mariage(demande)

    y = hauteur - 5 * cm
    for libelle, valeur in lignes:
        c.setFillColor(GRIS)
        c.setFont("Helvetica", 10)
        c.drawString(2 * cm, y, libelle)
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(6.5 * cm, y, str(valeur)[:85])
        y -= 0.9 * cm

    y -= 0.6 * cm
    c.setStrokeColor(colors.HexColor("#ececf1"))
    c.line(2 * cm, y, largeur - 2 * cm, y)
    y -= 0.8 * cm
    c.setFillColor(GRIS)
    c.setFont("Helvetica", 9)
    c.drawString(2 * cm, y, f"Référence de la demande : {acte.demande.reference}")
    c.drawString(2 * cm, y - 0.5 * cm, f"Établi le {_date(acte.date_etablissement)} par l'officier d'état civil "
                                        f"({acte.etabli_par.username}).")
    c.drawString(2 * cm, 1.5 * cm, "Document généré par l'application de gestion de l'état civil – "
                                   "toute falsification est passible de poursuites.")
    c.showPage()
    c.save()
    acte.fichier_pdf.save(f"{acte.numero_acte}.pdf", ContentFile(tampon.getvalue()), save=False)
