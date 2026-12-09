[English](README.md) | [العربية](README.ar.md)

# مقاضي — طلبات البيت (Maqadi)

مشروع مشارك في **هاكاثون نمكّن للذكاء الاصطناعي 2026** (22–30 نوفمبر 2026) ومطوّر في **الإصدار الثاني (Release 2)**.

تطبيق ويب عربي (**RTL**) وقابل للتثبيت كـ **PWA** لإدارة قائمة طلبات البيت المشتركة بين أفراد العائلة بدون حسابات معقدة أو كلمات مرور. الميزة الأساسية تتيح لك لصق رسائل الواتساب العائلية المتفرقة (أو الإدخال الصوتي بالعربية)، ليقوم الذكاء الاصطناعي — مع بديل مدمج يعمل بدون AI — باستخراج قائمة نظيفة ومصنفة بدون تكرار وجاهزة للمراجعة والتأكيد.

---

## المميزات الرئيسية

- **دخول فوري بكود البيت، تعدد الأجهزة، والأدوار:** إنشاء بيت جديد بكود دعوة من 8 خانات أو الانضمام برمز الدعوة واسم العرض واللون. يدعم الجلسات على أكثر من جهاز (`member_tokens`)، ومفتاح استرداد لمرة واحدة (`POST /me/recovery-key` و`POST /households/recover`)، وأدوار محمية من الخادم (`admin` مدير البيت / `member` فرد) عبر `domain/permissions.py` (`can()`) مع ترقية/تنزيل المديرين ومنع إزالة آخر مدير.
- **تحويل رسائل الواتساب بالذكاء الاصطناعي:** لصق محادثات العائلة لاستخراج اسم الغرض والكمية والملاحظة الاختيارية والتصنيف والأولوية واسم الطالب، مع كشف التكرار لدمجه مع القائمة المفتوحة ومعاينة النتائج وتعديل الملاحظات وتعيين من يجيبها قبل الحفظ. **لا يتم تخزين أو تسجيل النص الخام المُلصَق نهائياً.** يدعم `gemini` و`anthropic` مع بديل محلي يعمل بقواعد عربية عند ضبط `LLM_PROVIDER=none`.
- **الإدخال الصوتي العربي:** إملاء الطلبات صوتياً بالعربية (`ar-SA`) عبر Web Speech API مباشرةً بجانب الإضافة السريعة أو داخل نافذة اللصق.
- **ملاحظات المنتجات وتوقيت الطلب والشراء:** ملاحظات اختيارية على كل غرض (`≤ 200` حرف) في الإضافة السريعة والتعديل والمعاينة ووضع السوق. أوقات موثقة من الخادم بتوقيت `Asia/Amman` (`طلبه ...`، `اشتراه ... · بعد ...`)، شارة `قديم` للطلبات المفتوحة منذ أكثر من 3 أيام، وترتيب فوري في المتصفح (المستعجل أولاً، الأقدم أولاً، الأحدث أولاً).
- **تعيين من يجيب الغرض («أنا بجيبه») والفلاتر:** أي فرد يقدر يضغط «أنا بجيبه» بضغطة واحدة على الطلب غير المعيّن، وصاحب الطلب أو مدير البيت يقدر يعيّن فرداً محدداً في الإضافة السريعة والتعديل ومعاينة اللصق والصوت. مع فلاتر **«الكل / أغراضي / غير معيّنة»** في القائمة وفلتر **«أغراضي فقط»** في وضع السوق.
- **الحذف الآمن، سلة المحذوفات، وسجل التغييرات:** حذف ناعم (`deleted_at`) مع إشعار «تراجع» لمدة 5 ثوانٍ، وسلة محذوفات للمدير مع استرجاع وحذف نهائي تلقائي بعد 30 يوماً، وسجل أحداث (`item_events`) مكتوب في نفس المعاملة (آخر 100 حدث، بحد أقصى 5,000 حدث للبيت، بدون نص خام أو توكنات).
- **الأغراض المتكررة:** قوالب أسبوعية وكل أسبوعين وشهرية (`recurring_templates`) تراعي حدود الشهور بتوقيت `Asia/Amman`، وخيار «اجعله متكرراً» من نافذة التعديل، وشريط تأكيد عند فتح القائمة («أغراضك الأسبوعية، تضيفها؟») بدون أي مهام خلفية تلقائية.
- **اقتراحات ذكية من السجل:** إكمال تلقائي (`GET /items/suggestions?q=`) بعد حرفين مع تطبيع العربية (إزالة التشكيل والتطويل، توحيد `أ/إ/آ→ا`، `ة→ه`، `ى→ي`)، يعرض حتى 5 اقتراحات من سجل البيت مرتّبة بالتكرار والحداثة ويكمل التصنيف وآخر كمية وملاحظة تلقائياً.
- **وضع التسوق (`shop.html`) والسجل (`history.html`):** واجهة مركّزة أثناء التسوق بشريط تقدّم وتشييك بضغطة واحدة، وصفحة السجل لإعادة إضافة المشتريات وتبويبي سلة المحذوفات وسجل التغييرات لمدير البيت فقط.
- **مشاركة واتساب، PWA وإشعارات خلفية (Web Push):** تصدير القائمة مصنفة، تثبيت كتطبيق، وإشعارات VAPID فورية.
- **الخصوصية والأمان:** خطوط `IBM Plex Sans Arabic` مستضافة محلياً، بدون كوكيز تتبع، توكنات ومفاتيح استرداد مشفّرة بـ SHA-256، حماية من التخمين (Rate Limiting)، ترويسات أمان HTTP، صفحة سياسة خصوصية (`privacy.html`)، وحذف الحساب ذاتياً (`DELETE /api/v1/me`).

---

## التقنيات المستخدمة

- **الخادم (Backend):** Python 3.12، FastAPI، SQLAlchemy 2.0 (async)، SQLite (`aiosqlite`) محلياً / PostgreSQL (`asyncpg` مثل Supabase) في الإنتاج، `pydantic-settings`، `httpx`، `pywebpush`.
- **الترحيلات (Migrations):** ترحيلات مرقّمة متوافقة مع SQLite وPostgreSQL (`schema_version`) مع نسخ احتياطي تلقائي في SQLite وحارس إنتاج يتطلب تأكيد النسخة الاحتياطية في PostgreSQL (`MIGRATION_BACKUP_CONFIRMED=true`).
- **الواجهة (Frontend):** HTML / CSS / JavaScript ES Modules متعددة الصفحات (RTL عربي بالكامل، متجاوبة حتى شاشات 360px)، Service Worker (`sw.js`)، `manifest.webmanifest`، وخطوط `woff2` محلية.
- **الجودة والاختبارات:** `pytest`، `pytest-asyncio`، `ruff`، وGitHub Actions CI.
- **النشر:** Docker (`Dockerfile`) وRender (`render.yaml`).

---

## البنية المعمارية (Clean Architecture)

يتبع الخادم فصل الطبقات (`domain` ← `application` ← `interfaces` مع تنفيذ `infrastructure` للواجهات والربط في `composition.py`):

```text
backend/app/
├── domain/          # الكيانات (Entities)، التعدادات، الصلاحيات (can())، حساب المتكرر، تطبيع العربية، والواجهات (Ports)
├── application/     # حالات الاستخدام: البيوت، الأغراض، استيراد اللصق، المتكرر، الإشعارات
├── infrastructure/  # جداول SQLAlchemy، الترحيلات المرقّمة، المستودعات، Rate Limiter، Web Push، مستخرجات AI والقواعد
├── interfaces/      # مسارات FastAPI (/api/v1/*)، مخططات Pydantic، الاعتماديات، ومعالجة الأخطاء
├── composition.py   # ربط الطبقات وحقن الاعتماديات
├── config.py        # إعدادات البيئة (.env)
└── main.py          # تطبيق FastAPI وترويسات الأمان وCORS وتقديم ملفات الواجهة
```

```text
frontend/
├── index.html       # إنشاء بيت، الانضمام بكود، أو استرداد الحساب
├── list.html        # القائمة المشتركة، الإضافة السريعة، الاقتراحات الذكية، الفلاتر، المتكرر، الصوت، ولصق الواتساب
├── shop.html        # وضع السوق أثناء التسوق (مع فلتر «أغراضي فقط»)
├── history.html     # سجل المشتريات، وسلة المحذوفات وسجل التغييرات للمدير
├── household.html   # كود الدعوة، أدوار الأعضاء، مفتاح الاسترداد، الإشعارات، وحذف الحساب
├── privacy.html     # صفحة سياسة الخصوصية
├── css/             # المتغيرات، الأساسيات، المكونات، الصفحات، والخطوط المحلية
├── fonts/           # خطوط IBM Plex Sans Arabic المحلية (400، 500، 600)
├── icons/           # أيقونات SVG وPNG للـ PWA (192x192 و512x512)
├── js/              # عميل الـ API، حماية الصفحات، القائمة الجانبية، مكونات الوقت والصفوف، الصوت، ومنطق كل صفحة
├── manifest.webmanifest
└── sw.js            # Service Worker للكاش وإشعارات الخلفية
```

---

## نظرة على نقاط النهاية (API `/api/v1`)

| المجموعة | المسارات |
|---|---|
| الحالة | `GET /healthz` |
| البيت والحساب | `POST /households`، `POST /households/join`، `POST /households/recover`، `POST /me/recovery-key`، `POST /households/invite/rotate`، `PATCH /households/members/{member_id}/role`، `DELETE /households/members/{member_id}`، `GET /me`، `DELETE /me` |
| الأغراض | `GET /items` (`ETag`, `sort`, `filter`)، `POST /items`، `PATCH /items/{item_id}`، `DELETE /items/{item_id}`، `POST /items/{item_id}/restore`، `POST /items/{item_id}/status`، `POST /items/{item_id}/assign`، `DELETE /items/{item_id}/assign`، `GET /items/history`، `GET /items/trash`، `GET /items/events`، `GET /items/suggestions` (`?q=`)، `POST /items/clear-bought` |
| المتكرر | `GET /recurring`، `POST /recurring`، `PATCH /recurring/{template_id}`، `DELETE /recurring/{template_id}`، `GET /recurring/due`، `POST /recurring/apply` |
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
| `MIGRATION_BACKUP_CONFIRMED` | مطلوب ضبطه `true` عند تشغيل ترحيلات جديدة على PostgreSQL في الإنتاج | `false` |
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
- **Render:** ملف [`render.yaml`](render.yaml) يهيئ خدمة ويب Docker (`region: frankfurt`، `plan: free`) جاهزة للربط مع قاعدة بيانات PostgreSQL (مثل Supabase على المنفذ `5432` بصيغة `postgresql+asyncpg://...`). عند نشر ترحيلات جديدة على قاعدة إنتاج PostgreSQL، خُذ نسخة احتياطية أولاً واضبط `MIGRATION_BACKUP_CONFIRMED=true` في Environment Variables على Render.
