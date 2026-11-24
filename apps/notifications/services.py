from .models import Affichage, Niveau, Notification


def notifier(destinataire, titre: str, message: str, niveau: str = Niveau.INFO,
             affichage: str = Affichage.AUCUN, lien: str = "") -> Notification:
    """Enregistre une notification dans le centre de notifications du destinataire."""
    return Notification.objects.create(
        destinataire=destinataire, titre=titre, message=message,
        niveau=niveau, affichage=affichage, lien=lien,
    )
