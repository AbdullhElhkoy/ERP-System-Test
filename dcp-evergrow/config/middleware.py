"""لغة الواجهة: العربي هي الافتراضي، والتبديل بيتم من زرار اللغة بس.

Django الافتراضي بياخد لغة المتصفح (Accept-Language)، وده بيقلب الواجهة
لإنجليزي لأي حد متصفحه إنجليزي. هنا بنتجاهل لغة المتصفح: اللغة بتتحدد من
اختيار المستخدم (session/cookie)، وإلا العربي.
"""

from django.conf import settings
from django.middleware.locale import LocaleMiddleware
from django.utils import translation


class ArabicDefaultLocaleMiddleware(LocaleMiddleware):
    """نفس LocaleMiddleware، بس من غير Accept-Language."""

    def process_request(self, request):
        language = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME)
        if language not in dict(settings.LANGUAGES):
            language = settings.LANGUAGE_CODE
        translation.activate(language)
        request.LANGUAGE_CODE = translation.get_language()
