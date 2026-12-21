# Dcp Evergrow

تطبيق مصنع DCP، مستقل تمامًا عن الـERP: مشروع Django لوحده، قاعدة بيانات لوحدها،
مستخدمين لوحدهم، وتصميم إيفرجرو جوه التطبيق. المستودع واحد، والنشر منفصل.

## التشغيل محليًا

```bash
cd dcp-evergrow
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

من غير `DATABASE_URL` بيشتغل على SQLite محلي. في الإنتاج لازم `DATABASE_URL`.

## أول مرة

أول ما تفتح الموقع ومفيش أي حساب، بيوديك على `/setup/` وتعمل حساب رئيس القسم.
بعد كده الشاشة دي بتتقفل، وباقي الـ35 حساب بيتعملوا من `/users/` (رئيس القسم أو المدير):
الاسم، اسم المستخدم، الدور، مجموعة الوردية، وكلمة سر أولية. وكل واحد يقدر يغيّر
كلمة السر بتاعته من اسمه فوق.

## النشر على Render

- نوع الخدمة: Web Service · Python 3 · الخطة المجانية
- Root Directory: `dcp-evergrow`
- Build Command: `./build.sh`
- Start Command: `gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2`
- Health Check Path: `/login/`
- Auto-Deploy: على فرع `dcp/standalone`

متغيرات البيئة:

| المتغير | إجباري | الغرض |
|---|---|---|
| `DATABASE_URL` | أيوه | قاعدة البيانات (Neon أو غيرها) |
| `DJANGO_SECRET_KEY` | أيوه | مفتاح Django |
| `DJANGO_ALLOWED_HOSTS` | مستحسن | الدومين، مثال `dcp-evergrow.onrender.com` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | مستحسن | نفس الدومين بـ https |
| `DJANGO_DEBUG` | لا | `1` يفتح وضع التطوير (بيفصل https redirect) |

## ملاحظة على الخطة المجانية

الخدمة المجانية بتنام بعد فترة سكون، وأول فتح بعدها بياخد حوالي 50 ثانية.
الاستخدام اليومي المنتظم بيخليها صاحية، ومفيش أي ping صناعي بيصحّيها.

## اللي موجود في المرحلة الأولى

حدود المواصفة بتاريخ سريان · الأساس الإحصائي · I-MR بتلات قواعد · المطابقة
و Cp/Cpk و Pp/Ppk على اليوم الكامل من 21 عينة · باريتو وخريطة p · الإنتاج بالطن
يوم ووردية وسايلو وباتش · تصدير Excel وطباعة PDF · تقرير مصنع DCP (C-1-10)
كأساس للبيانات: عينة ممثلة، ترقيم متسلسل جوه الدورة، وتصنيف محسوب من الكيمياء.
