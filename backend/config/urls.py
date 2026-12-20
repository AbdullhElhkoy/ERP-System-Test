from django.contrib import admin
from django.urls import path, include
from plants.org_views import org_tree
from django.conf.urls.i18n import i18n_patterns

import config.admin  # noqa: F401  - بيفعّل تقسيم صفحة الأدمن بتاعة factory
from config import views as config_views

urlpatterns = [
    path("org/structure/", org_tree, name="org_tree"),
    path('', config_views.home, name='home'),
    path('i18n/', include('django.conf.urls.i18n')),
    path('i18n/language/', config_views.language_settings, name='language_settings'),
    path('admin/', admin.site.urls),
    path('warehousing/', include('warehousing.urls')),
    path('factory/', include('factory.urls')),
    path('hr/', include('hr.urls')),
    path('it/', include('it.urls')),
    path('api/analytics/', include('analytics.api_urls')),
    path('analytics/', include('analytics.urls')),
]
