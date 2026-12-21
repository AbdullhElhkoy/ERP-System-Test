"""لغة الواجهة: العربي هي الافتراضي، والتبديل بيتم من زرار اللغة بس.

Django الافتراضي بياخد لغة المتصفح (Accept-Language)، وده بيقلب الواجهة
لإنجليزي لأي حد متصفحه إنجليزي. هنا بنتجاهل لغة المتصفح: اللغة بتتحدد من
اختيار المستخدم (session/cookie)، وإلا العربي.
"""

from django.conf import settings
from django.middleware.locale import LocaleMiddleware
from django.utils import translation


class ArabicDefaultLocaleMiddleware(LocaleMiddleware):
    def get_language_from_request(self, request, check_path=False):
        if check_path:
            lang = super().get_language_from_request(request, check_path=True)
            if lang:
                return lang

        session = getattr(request, "session", None)
        if session is not None:
            lang = session.get(translation.LANGUAGE_SESSION_KEY)
            if lang:
                return lang

        lang = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
        if lang:
            return lang

        return settings.LANGUAGE_CODE
