from django.urls import include, path

urlpatterns = [
    path("", include("dcp.urls")),
    path("", include("accounts.urls")),
]
