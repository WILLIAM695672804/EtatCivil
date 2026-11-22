from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/", include("config.api_urls")),
    path("", include("apps.web.urls")),
]

# Les PDF des actes ne sont jamais servis directement depuis /media/ :
# ils passent par /api/actes/<numero>/pdf/, qui contrôle l'accès (RG3).
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
