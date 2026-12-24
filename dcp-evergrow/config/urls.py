from django.conf.urls.i18n import i18n_patterns  # noqa: F401
from django.urls import include, path

from dcp import pwa

urlpatterns = [
    path("i18n/", include("django.conf.urls.i18n")),
    # PWA + Android asset links from the root, so the worker keeps root scope.
    path("manifest.json", pwa.manifest, name="pwa_manifest"),
    path("sw.js", pwa.service_worker, name="pwa_service_worker"),
    path(".well-known/assetlinks.json", pwa.assetlinks, name="pwa_assetlinks"),
    path("", include("dcp.urls")),
    path("", include("accounts.urls")),
]

# صفحات الأخطاء
handler403 = "dcp.errors.permission_denied"
handler404 = "dcp.errors.not_found"
handler500 = "dcp.errors.server_error"
