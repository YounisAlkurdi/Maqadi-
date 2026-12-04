[English](README.md) | [العربية](README.ar.md)

# مقاضي — طلبات البيت (Maqadi)

مشروع مشارك في **هاكاثون نمكّن للذكاء الاصطناعي 2026** (22–30 نوفمبر 2026).

تطبيق ويب عربي (**RTL**) وقابل للتثبيت كـ **PWA** لإدارة قائمة طلبات البيت المشتركة بين أفراد العائلة بدون حسابات معقدة أو كلمات مرور. الميزة الأساسية تتيح لك لصق رسائل الواتساب العائلية المتفرقة (أو الإدخال الصوتي بالعربية)، ليقوم الذكاء الاصطناعي — مع بديل مدمج يعمل بدون AI — باستخراج قائمة نظيفة ومصنفة بدون تكرار وجاهزة للمراجعة والتأكيد.

---

## المميزات الرئيسية

- **دخول فوري بكود البيت وصلاحيات:** إنشاء بيت جديد بكود دعوة من 8 خانات أو الانضمام برمز الدعوة واسم العرض واللون (مع دعم العودة لنفس الحساب عند استخدام نفس الاسم والكود، ودعم الحفظ التلقائي في مدير كلمات المرور). منشئ البيت يحصل على دور **مدير البيت (`admin`)** لتجديد كود الدعوة أو إزالة الأعضاء.
- **تحويل رسائل الواتساب بالذكاء الاصطناعي:** لصق محادثات العائلة لاستخراج اسم الغرض والكمية والتصنيف والأولوية واسم الطالب، مع كشف التكرار لدمجه مع القائمة المفتوحة ومعاينة النتائج قبل الحفظ. **لا يتم تخزين أو تسجيل النص الخام المُلصَق نهائياً.** يدعم `gemini` و`anthropic` مع fallback محلي يعمل بقواعد عربية عند ضبط `LLM_PROVIDER=none`.
- **الإدخال الصوتي العربي:** إملاء الطلبات صوتياً بالعربية (`ar-SA`) عبر Web Speech API مباشرةً بجانب الإضافة السريعة أو داخل نافذة اللصق.
- **قائمة مصنفة واقتراحات تلقائية:** 8 تصنيفات جاهزة (خضار وفواكه، ألبان وبيض، لحوم ودواجن، مخبوزات، تموين جاف، منظفات، صيدلية، أخرى)، ترتيب الأولوية للمستعجل أولاً، مزامنة خفيفة عبر `ETag` (`304 Not Modified`)، واقتراح تلقائي لأسماء الأغراض حسب تكرار شراء البيت (مع قائمة عربية افتراضية للبيوت الجديدة).
- **وضع التسوق (`shop.html`):** واجهة مركّزة أثناء التسوق بأزرار كبيرة للتشييك بضغطة واحدة وإخفاء المكتمل.
- **سجل المشتريات (`history.html`):** عرض آخر الأغراض المشتراة مع إمكانية إعادة إضافتها للقائمة بضغطة واحدة وأرشفة المشتريات (`clear-bought`).
- **مشاركة عبر واتساب:** تنسيق القائمة المفتوحة مصنفة ومرتبة لمشاركتها عبر Web Share API أو النسخ أو رابط واتساب مباشر.
- **PWA وإشعارات خلفية (Web Push):** قابل للتثبيت على الجوال والكمبيوتر مع كاش عبر Service Worker (`sw.js`) وإشعارات VAPID فورية عند إضافة أو تحديث الأغراض.
- **الخصوصية والأمان:** خطوط `IBM Plex Sans Arabic` مستضافة محلياً (بدون طلبات لـ Google Fonts)، بدون كوكيز تتبع، توكنات مشفّرة بـ SHA-256، حماية من التخمين (Rate Limiting)، ترويسات أمان HTTP (`Content-Security-Policy` و`X-Frame-Options` و`X-Content-Type-Options` وغيرها)، صفحة سياسة خصوصية (`privacy.html`)، وخيار **حذف الحساب والبيانات (`DELETE /api/v1/me`)**.

---

## التقنيات المستخدمة

- **الخادم (Backend):** Python 3.12، FastAPI، SQLAlchemy 2.0 (async)، SQLite (`aiosqlite`) محلياً / PostgreSQL (`asyncpg` مثل Supabase) في الإنتاج، `pydantic-settings`، `httpx`، `pywebpush`.
- **الواجهة (Frontend):** HTML / CSS / JavaScript ES Modules متعددة الصفحات (بدون أطر عمل، RTL عربي بالكامل، مصممة للابتوب ومتجاوبة حتى شاشات 360px)، Service Worker (`sw.js`)، `manifest.webmanifest`، وخطوط `woff2` محلية.
- **الجودة والاختبارات:** `pytest`، `pytest-asyncio`، `ruff`، وGitHub Actions CI.
- **النشر:** Docker (`Dockerfile`) وRender (`render.yaml`).

---

## البنية المعمارية (Clean Architecture)

يتبع الخادم فصل الطبقات (`domain` ← `application` ← `interfaces` مع تنفيذ `infrastructure` للواجهات والربط في `composition.py`):

```text
backend/app/
├── domain/          # الكيانات (Entities)، التعدادات، الأخطاء، تطبيع العربية، والواجهات (Ports)
├── application/     # حالات الاستخدام: البيوت، الأغراض، استيراد اللصق، الإشعارات
├── infrastructure/  # جداول ومستودعات SQLAlchemy، قاعدة البيانات، Rate Limiter، Web Push، مستخرجات AI والقواعد
├── interfaces/      # مسارات FastAPI (/api/v1/*)، مخططات Pydantic، الاعتماديات، ومعالجة الأخطاء
├── composition.py   # ربط الطبقات وحقن الاعتماديات
├── config.py        # إعدادات البيئة (.env)
└── main.py          # تطبيق FastAPI وترويسات الأمان وCORS وتقديم ملفات الواجهة
```

```text
frontend/
├── index.html       # إنشاء بيت أو الانضمام بكود
├── list.html        # القائمة المشتركة، الإضافة السريعة، الاقتراحات، الصوت، ولصق الواتساب
├── shop.html        # وضع السوق أثناء التسوق
├── history.html     # سجل المشتريات وإعادة الإضافة
├── household.html   # كود الدعوة، أدوار الأعضاء، الإشعارات، وحذف الحساب
├── privacy.html     # صفحة سياسة الخصوصية
├── css/             # المتغيرات، الأساسيات، المكونات، الصفحات، والخطوط المحلية
├── fonts/           # خطوط IBM Plex Sans Arabic المحلية (400، 500، 600)
├── icons/           # أيقونات SVG وPNG للـ PWA (192x192 و512x512)
├── js/              # عميل الـ API، حماية الصفحات، القائمة الجانبية، الصوت، ومنطق كل صفحة
├── manifest.webmanifest
└── sw.js            # Service Worker للكاش وإشعارات الخلفية
```

---

## نظرة على نقاط النهاية (API `/api/v1`)

| المجموعة | المسارات |
|---|---|
| الحالة | `GET /healthz` |
| البيت والحساب | `POST /households`، `POST /households/join`، `POST /households/invite/rotate`، `GET /me`، `DELETE /me`، `DELETE /households/members/{member_id}` |
| الأغراض | `GET /items` (ETag)، `POST /items`، `PATCH /items/{item_id}`، `POST /items/{item_id}/status`، `GET /items/history`، `GET /items/suggestions`، `POST /items/clear-bought` |
| استيراد اللصق | `POST /paste/preview`، `POST /paste/confirm` |
| الإشعارات | `GET /push/vapid-public-key`، `POST /push/subscribe`، `DELETE /push/subscribe`، `POST /push/test` |

---

## التشغيل المحلي

```bash
cd backend && uv sync --extra dev
cp ../.env.example ../.env
cd backend && uv run uvicorn app.main:app --reload
```

أو باستخدام اختصارات `Makefile`:

```bash
make run      # تشغيل الخادم المحلي (من backend/)
make test     # تشغيل اختبارات pytest
make lint     # فحص ruff check و ruff format --check
make format   # تنسيق الكود عبر ruff
```

افتح `http://localhost:8000` في المتصفح، و`http://localhost:8000/api/v1/healthz` للتحقق من الخادم، و`http://localhost:8000/docs` لتوثيق Swagger.

---

## متغيرات البيئة

راجع ملف [`.env.example`](.env.example) للتفاصيل الكاملة:

| المتغير | الوصف | الافتراضي / مثال |
|---|---|---|
| `APP_ENV` | بيئة التشغيل (`dev` / `production`) | `dev` |
| `DATABASE_URL` | SQLite محلياً أو PostgreSQL (`postgresql+asyncpg://...`) | `sqlite+aiosqlite:///./maqadi.db` |
| `TOKEN_PEPPER` | قيمة سرية لحماية التوكنات في الإنتاج | `change-me-in-production` |
| `LLM_PROVIDER` | مزود الذكاء الاصطناعي: `none` أو `gemini` أو `anthropic` | `none` |
| `LLM_API_KEY` | مفتاح الـ API للمزود المختار (اختياري عند `none`) | `""` |
| `LLM_MODEL` | اسم النموذج (مثل `gemini-2.0-flash`) | `""` |
| `LLM_TIMEOUT_SECONDS` | مهلة طلب الذكاء الاصطناعي بالثواني | `12` |
| `MAX_PASTE_CHARS` | الحد الأقصى لعدد أحرف النص المُلصَق | `6000` |
| `CORS_ORIGINS` | النطاقات المسموح بها (مفصولة بفاصلة) | `http://localhost:8000` |
| `VAPID_PUBLIC_KEY` | مفتاح VAPID العام للإشعارات (اختياري) | `""` |
| `VAPID_PRIVATE_KEY` | مفتاح VAPID الخاص بصيغة PEM (اختياري) | `""` |
| `VAPID_SUBJECT` | بريد التواصل الخاص بـ VAPID (`mailto:...`) | `mailto:admin@maqadi.app` |

> يعمل التطبيق بشكل كامل حتى عند ضبط `LLM_PROVIDER=none` باستخدام محلل القواعد العربية المدمج.

---

## النشر (Docker و Render)

- **Docker:** ملف [`Dockerfile`](Dockerfile) يبني صورة متعددة المراحل (Python 3.12) تخدم الخادم والواجهة معاً على المنفذ `8000`.
- **Render:** ملف [`render.yaml`](render.yaml) يهيئ خدمة ويب Docker (`region: frankfurt`، `plan: free`) جاهزة للربط مع قاعدة بيانات PostgreSQL (مثل Supabase على المنفذ `5432` بصيغة `postgresql+asyncpg://...`).
