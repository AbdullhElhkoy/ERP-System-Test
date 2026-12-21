from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.urls import re_path
from django.views.static import serve as static_serve

from plants.company_views import company_edit, company_home, company_setup, company_switch, plant_detail
from plants.org_views import company_branding, org_tree
from django.conf.urls.i18n import i18n_patterns

import config.admin  # noqa: F401  - بيفعّل تقسيم صفحة الأدمن بتاعة factory
from config import views as config_views
from core import reset_views

urlpatterns = [
    # الشركة جذر النظام: أول تشغيل، صفحة الشركة، مصانعها، وتبديل الشركة
    path("company/setup/", company_setup, name="company_setup"),
    path("company/switch/", company_switch, name="company_switch"),
    path("company/", company_home, name="company_home"),
    path("company/<int:company_id>/", company_home, name="company_home"),
    path("company/<int:company_id>/edit/", company_edit, name="company_edit"),
    path("plant/<int:plant_id>/", plant_detail, name="plant_detail"),
    path("org/structure/", org_tree, name="org_tree"),
    path("org/company/<int:company_id>/branding/", company_branding, name="company_branding"),
    # ملفات الشعار المرفوعة: الوسائط محلية على السيرفر (on-prem). على استضافة بقرص مؤقت
    # الملفات دي بتضيع مع كل نشر، والأصول المرفقة مع النظام (static/branding) هي اللي بتفضل.
    re_path(r"^media/(?P<path>.*)$", static_serve, {"document_root": settings.MEDIA_ROOT}),
    path('', config_views.home, name='home'),
    path('i18n/', include('django.conf.urls.i18n')),
    path('i18n/language/', config_views.language_settings, name='language_settings'),
    path('help/', config_views.help_page, name='help'),
    path('settings/reset/', reset_views.system_reset, name='system_reset'),
    path('', include('core.urls')),
    path('admin/', admin.site.urls),
    path('warehousing/', include('warehousing.urls')),
    path('factory/', include('factory.urls')),
    path('orders/', include('orders.urls')),
    path('quality/', include('quality_control.urls')),
    path('lab/', include('lab.urls')),
    path('hr/', include('hr.urls')),
    path('it/', include('it.urls')),
    path('api/analytics/', include('analytics.api_urls')),
    path('analytics/', include('analytics.urls')),
    path('dcp/', include('dcp.urls')),
]
