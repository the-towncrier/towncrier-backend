from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("apps.core.urls")),
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.stories.urls")),
    path("api/", include("apps.messaging.urls")),
    path("api/", include("apps.payments.urls")),
    path("api/", include("apps.subscribers.urls")),
    # Brevo tracking and inbound webhooks: /anymail/brevo/tracking/ and /anymail/brevo/inbound/
    path("anymail/", include("anymail.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]
