"""Centre de notifications (commun à tous les rôles)."""
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Affichage, Niveau, Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "titre", "message", "niveau", "affichage", "lien", "lue", "date"]


class NotificationCreationSerializer(serializers.Serializer):
    """Le navigateur enregistre ici les modales et toasts affichés côté client."""

    titre = serializers.CharField(max_length=120)
    message = serializers.CharField(max_length=2000)
    niveau = serializers.ChoiceField(choices=Niveau.choices, default=Niveau.INFO)
    affichage = serializers.ChoiceField(choices=Affichage.choices, default=Affichage.MODALE)
    lien = serializers.CharField(max_length=200, required=False, allow_blank=True)

    def validate_lien(self, v):
        if v and not v.startswith("/"):
            raise serializers.ValidationError("Lien interne uniquement.")
        return v


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def notifications(request):
    if request.method == "POST":
        s = NotificationCreationSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        n = Notification.objects.create(destinataire=request.user, lue=True, **s.validated_data)
        return Response(NotificationSerializer(n).data, status=201)
    qs = request.user.notifications.all()
    if request.query_params.get("non_lues") == "1":
        qs = qs.filter(lue=False)
    return Response(NotificationSerializer(qs[:200], many=True).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def compteur(request):
    return Response({"non_lues": request.user.notifications.filter(lue=False).count()})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def marquer_lue(request, pk):
    n = get_object_or_404(Notification, pk=pk, destinataire=request.user)
    n.lue = True
    n.save(update_fields=["lue"])
    return Response(NotificationSerializer(n).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def tout_lire(request):
    nb = request.user.notifications.filter(lue=False).update(lue=True)
    return Response({"marquees": nb})
