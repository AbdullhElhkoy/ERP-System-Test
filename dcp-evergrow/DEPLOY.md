# خطوات النشر — Dcp Evergrow

1. **قاعدة البيانات**: قاعدة Postgres لوحدها (Neon). خد `DATABASE_URL` كامل مع `sslmode=require`.
2. **خدمة Render جديدة** (Web Service · Python 3 · Free):
   - المستودع: `AbdullhElhkoy/ERP-System-Test`
   - الفرع: `dcp/standalone`
   - Root Directory: `dcp-evergrow`
   - Build: `./build.sh`
   - Start: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2`
   - Health Check: `/login/`
   - Auto-Deploy: On
3. **المتغيرات**: `DATABASE_URL` · `DJANGO_SECRET_KEY` (قيمة عشوائية طويلة) ·
   `DJANGO_ALLOWED_HOSTS=dcp-evergrow.onrender.com` ·
   `DJANGO_CSRF_TRUSTED_ORIGINS=https://dcp-evergrow.onrender.com`
4. **أول حساب**: افتح `/setup/` واعمل حساب رئيس القسم، وبعدها `/users/` لباقي الـ35.
5. **شيل القديم**: بعد التأكد من الجديد، امسح `backend/dcp` وسطري الربط من فرع
   `design/modern-product` وأعد نشر الـERP، فمسار `/dcp/` يختفي من الـERP.
