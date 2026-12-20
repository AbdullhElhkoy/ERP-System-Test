from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils.translation import get_language


def home(request):
    """Root URL: the admin is the front door of this app."""
    user = request.user
    if user.is_authenticated and user.is_staff:
        return redirect(reverse('admin:index'))
    return redirect(reverse('admin:login'))


def language_settings(request):
    if request.method == 'POST':
        next_url = request.POST.get('next', '/')
        response = redirect(next_url)
        lang_code = request.POST.get('language')
        if lang_code:
            response.set_cookie(
                'django_language',
                lang_code,
                max_age=365 * 24 * 60 * 60,
                samesite='Lax',
            )
            if hasattr(request, 'session') and request.session.session_key:
                request.session['django_language'] = lang_code
        return response
    current = get_language()
    return render(request, 'language_settings.html', {
        'current_language': current,
    })


def help_page(request):
    """How the system is laid out: the same rail groups, plus the plant flow."""
    from django.contrib import admin as _admin
    from django.shortcuts import render
    from factory.templatetags.cfx_i18n import rail_groups

    context = _admin.site.each_context(request)
    context["groups"] = rail_groups(context.get("available_apps"), request.path)
    return render(request, "admin/help.html", context)
