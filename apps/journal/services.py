from apps.comptes.models import Role

from .models import EntreeJournal, TypeAuteur


def journaliser(auteur, action: str, objet_type: str = "", objet_reference: str = "", details: str = "") -> EntreeJournal | None:
    """RG12 : inscrit une action d'agent ou d'administrateur au journal (immuable)."""
    if auteur.role == Role.AGENT:
        type_auteur = TypeAuteur.AGENT
    elif auteur.role == Role.SUPER_ADMIN:
        type_auteur = TypeAuteur.ADMIN
    else:
        return None  # les actions des citoyens ne sont pas journalisées
    return EntreeJournal.objects.create(
        type_auteur=type_auteur,
        auteur=auteur,
        action=action,
        objet_type=objet_type,
        objet_reference=str(objet_reference),
        details=details,
    )
