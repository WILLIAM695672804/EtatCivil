"""Erreurs métier et format des erreurs de l'API.

Deux familles d'erreurs, conformément aux décisions UX de l'équipe :
- erreurs de saisie (400) : `{"type": "saisie", "champs": {"champ": ["message"]}}`,
  affichées sous le champ concerné ;
- erreurs bloquantes (règle métier refusée, accès refusé…) :
  `{"type": "regle_metier", "titre", "detail", "marche_a_suivre"}`, affichées
  dans une modale.
"""
from django.core.exceptions import PermissionDenied, ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler


class RegleMetierErreur(Exception):
    """Refus d'une règle de gestion (RGx). S'affiche dans une modale."""

    def __init__(self, titre: str, detail: str, marche_a_suivre: str = "", regle: str = "", code_http: int = 409):
        super().__init__(detail)
        self.titre = titre
        self.detail = detail
        self.marche_a_suivre = marche_a_suivre
        self.regle = regle
        self.code_http = code_http

    def en_dict(self) -> dict:
        return {
            "type": "regle_metier",
            "titre": self.titre,
            "detail": self.detail,
            "marche_a_suivre": self.marche_a_suivre,
            "regle": self.regle,
        }


class ErreurSaisie(Exception):
    """Erreur de saisie rattachée à un ou plusieurs champs."""

    def __init__(self, champs: dict[str, str | list[str]]):
        super().__init__("Erreur de saisie")
        self.champs = {k: v if isinstance(v, list) else [v] for k, v in champs.items()}


def _aplatir(detail, prefixe=""):
    """Transforme les erreurs imbriquées de DRF en {"pere.nom": [...]}."""
    resultat = {}
    if isinstance(detail, dict):
        for cle, valeur in detail.items():
            nom = f"{prefixe}.{cle}" if prefixe else str(cle)
            resultat.update(_aplatir(valeur, nom))
    elif isinstance(detail, list) and detail and not isinstance(detail[0], (dict, list)):
        resultat[prefixe or "non_field_errors"] = [str(m) for m in detail]
    elif isinstance(detail, list):
        for i, valeur in enumerate(detail):
            resultat.update(_aplatir(valeur, f"{prefixe}.{i}"))
    else:
        resultat[prefixe or "non_field_errors"] = [str(detail)]
    return resultat


def gestionnaire_exceptions(exc, context):
    if isinstance(exc, RegleMetierErreur):
        return Response(exc.en_dict(), status=exc.code_http)
    if isinstance(exc, ErreurSaisie):
        return Response({"type": "saisie", "champs": exc.champs}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(exc, DjangoValidationError):
        champs = exc.message_dict if hasattr(exc, "error_dict") else {"non_field_errors": exc.messages}
        return Response({"type": "saisie", "champs": champs}, status=status.HTTP_400_BAD_REQUEST)
    if isinstance(exc, Http404):
        exc = exceptions.NotFound("Élément introuvable.")
    if isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied()

    reponse = exception_handler(exc, context)
    if reponse is None:
        return None
    if isinstance(exc, exceptions.ValidationError):
        reponse.data = {"type": "saisie", "champs": _aplatir(reponse.data)}
    elif isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        reponse.data = {
            "type": "regle_metier",
            "titre": "Session expirée",
            "detail": "Vous devez vous reconnecter pour continuer.",
            "marche_a_suivre": "Reconnectez-vous avec votre identifiant et votre mot de passe.",
            "regle": "",
        }
    elif isinstance(exc, exceptions.PermissionDenied):
        reponse.data = {
            "type": "regle_metier",
            "titre": "Accès refusé",
            "detail": str(exc.detail) if exc.detail != exceptions.PermissionDenied.default_detail
            else "Vous n'avez pas l'autorisation d'effectuer cette action.",
            "marche_a_suivre": "",
            "regle": "",
        }
    else:
        reponse.data = {
            "type": "regle_metier",
            "titre": "Action impossible",
            "detail": str(getattr(exc, "detail", exc)),
            "marche_a_suivre": "",
            "regle": "",
        }
    return reponse
