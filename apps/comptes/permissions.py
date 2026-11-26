from rest_framework.permissions import BasePermission


class EstCitoyen(BasePermission):
    message = "Cet espace est réservé aux citoyens."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.est_citoyen)


class EstAgent(BasePermission):
    message = "Cet espace est réservé aux agents d'état civil."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.est_agent)


class EstSuperAdmin(BasePermission):
    message = "Cet espace est réservé au super administrateur."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.est_super_admin)


class EstAgentOuCitoyen(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and (u.est_agent or u.est_citoyen))
