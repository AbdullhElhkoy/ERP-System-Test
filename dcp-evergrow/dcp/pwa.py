"""واجهة PWA لتطبيق Dcp Evergrow: المانيفست، الـservice worker، وasset links.

التلاتة بيتخدموا من جذر الموقع عن قصد:
- المانيفست والـservice worker لازم يكونوا على نفس الأصل، والـworker محتاج
  scope من الجذر عشان يقدر يرد بصفحة «لا يوجد اتصال» على أي تنقل.
- asset links لازم يكون على /.well-known/assetlinks.json عشان كروم يثق
  في تطبيق الأندرويد اللي بيفتح نفس الموقع.

مفيش أي بيانات هنا: الـworker بيخزّن ملفات ثابتة بس.
"""

from django.http import HttpResponse, JsonResponse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

APP_NAME = "Dcp Evergrow"

# تطبيق أندرويد: نفس اسم الحزمة والبصمة اللي في مفتاح التوقيع.
ANDROID_PACKAGE = "com.evergrow.dcp"
SIGNING_SHA256 = "60:5B:B1:B5:A0:7C:54:DD:EC:25:7B:12:FE:5D:1B:C3:4C:82:80:0A:2B:31:6D:77:71:06:0F:C5:5E:E5:48:3D"

_ICON = "/static/branding/evergrow/"

MANIFEST = {
    "name": APP_NAME,
    "short_name": APP_NAME,
    "description": "تسجيل بيانات معمل DCP · إيفرجرو",
    "lang": "ar",
    "dir": "rtl",
    "start_url": "/",
    "scope": "/",
    "display": "standalone",
    "orientation": "portrait-primary",
    "background_color": "#f8fafc",
    "theme_color": "#ffffff",
    "icons": [
        {"src": _ICON + "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": _ICON + "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": _ICON + "icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}

ASSET_LINKS = [
    {
        "relation": ["delegate_permission/common.handle_all_urls"],
        "target": {
            "namespace": "android_app",
            "package_name": ANDROID_PACKAGE,
            "sha256_cert_fingerprints": [SIGNING_SHA256],
        },
    }
]

SERVICE_WORKER = r"""
/* Dcp Evergrow — service worker.
   بيخزّن الملفات الثابتة بس. صفحات البيانات والتقارير وصفحة الدخول
   مش بتتخزن أبدًا: أي طلب عليها بيروح للشبكة على طول. */
const VERSION = 'dcp-static-v1';
const OFFLINE_URL = '/static/dcp/offline.html';
const PRECACHE = [
  OFFLINE_URL,
  '/manifest.json',
  '/static/dcp/dcp.css',
  '/static/design/chemflow.css',
  '/static/branding/evergrow/evergrow-logo.svg',
  '/static/branding/evergrow/favicon-32.png',
  '/static/branding/evergrow/apple-touch-icon-180.png',
  '/static/branding/evergrow/icon-192.png',
  '/static/branding/evergrow/icon-512.png',
  '/static/branding/evergrow/icon-maskable-512.png',
  '/static/fonts/inter-latin-ext-wght-normal.woff2',
  '/static/fonts/inter-latin-wght-normal.woff2',
  '/static/fonts/plex-arabic-400.woff2',
  '/static/fonts/plex-arabic-500.woff2',
  '/static/fonts/plex-arabic-600.woff2',
  '/static/fonts/plex-arabic-700.woff2',
  '/static/fonts/plex-latin-400.woff2',
  '/static/fonts/plex-latin-600.woff2'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(VERSION)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function isCacheable(url) {
  if (url.origin !== self.location.origin) return false;
  return url.pathname.startsWith('/static/') || url.pathname === '/manifest.json';
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  let url;
  try { url = new URL(request.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;

  // التنقل بين الصفحات: الشبكة دايمًا. لو مفيش نت، صفحة «لا يوجد اتصال».
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(() =>
        caches.match(OFFLINE_URL).then((cached) => cached || new Response(
          '<!doctype html><meta charset="utf-8"><title>لا يوجد اتصال</title><p style="font-family:sans-serif;padding:24px">لا يوجد اتصال بالإنترنت.</p>',
          { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } }
        ))
      )
    );
    return;
  }

  // الملفات الثابتة بس: من الشبكة، ولو مفيش نت من الكاش.
  if (isCacheable(url)) {
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response && response.ok) {
            const copy = response.clone();
            caches.open(VERSION).then((cache) => cache.put(request, copy)).catch(() => {});
          }
          return response;
        })
        .catch(() => caches.match(request).then((cached) => cached || Response.error()))
    );
  }
});
""".strip() + "\n"


@require_GET
@cache_control(no_cache=True, max_age=0)
def manifest(request):
    response = JsonResponse(MANIFEST, json_dumps_params={"ensure_ascii": False})
    response["Content-Type"] = "application/manifest+json"
    return response


@require_GET
@cache_control(no_cache=True, max_age=0)
def service_worker(request):
    response = HttpResponse(SERVICE_WORKER, content_type="application/javascript")
    # عشان الـworker يقدر يرد على أي مسار في الموقع، مش على /static/ بس.
    response["Service-Worker-Allowed"] = "/"
    return response


@require_GET
@cache_control(max_age=300)
def assetlinks(request):
    return JsonResponse(ASSET_LINKS, safe=False)
