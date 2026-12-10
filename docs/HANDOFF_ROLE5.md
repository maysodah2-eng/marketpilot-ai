# تسليم الـ Main Agent لـ Role 5 (عبد الرحمن)

من: Mays (Role 2) — الـ Main Agent والـ Router.
الهدف من هالملف: تشغّل الـ Main Agent عندك، وتربطه مع الـ Dashboard والـ UI، وتعرف شو شغّال وشو لسا stub.

العقد الرسمي بين الكل: [`docs/contracts.md`](contracts.md) (v1.2). تفاصيل الـ Router الداخلية: [`docs/router_internals.md`](router_internals.md).

---

## 1. شو جاهز وشو stub

| الجزء | الحالة |
|---|---|
| **Router** (بيصنّف كل رسالة لـ 19 `sub_intent`، وبيحوّلها لـ 5 وجهات) | **جاهز.** شغّال على Claude (`claude-haiku-5-5`)، وGroq خيار للمقارنة |
| قواعد الـ Router (خصم، ثقة منخفضة، رسالة بدون نص، owner فقط من `dashboard`/`test`) | **جاهزة** |
| الـ Webhook `POST /webhook/main-agent` + الرد للـ UI (قسم 9 بالعقد) | **جاهز** |
| التحويل للمالك + جدول `escalations` | **جاهز** (النص اللي بيوصل للزبون ورسالة المالك ثابتة بالكود، مش من `business_profile.tone` لسا) |
| تسجيل كل قرار بجدول `agent_logs` | **جاهز** |
| الـ Agents الثلاثة (customer_service، marketing، seo) | **stubs**: بيرجعوا رد تجريبي `[STUB] ...` بصيغة العقد. الـ agents الحقيقية بتنربط لما تجهز |
| قناة web chat و WhatsApp | **لسا ما انبنوا** |
| قياس دقة الـ Router على الـ 120 رسالة النهائية | **لسا ما انعمل** (بس على 30 رسالة dev للضبط) |

---

## 2. التشغيل خطوة خطوة (Windows)

**المتطلبات:** Docker Desktop شغّال، وGit، وPython 3 (للـ eval بس).

### 2.1 جهّز الـ `.env`
```powershell
cd n8n\main_agent
copy .env.example .env
notepad .env
```
عبّي:
- `POSTGRES_PASSWORD` و `N8N_ENCRYPTION_KEY`: أي كلمات طويلة عشوائية من عندك.
- `ANTHROPIC_API_KEY`: **مفتاحك أنت** (المفتاح الخاص فيك، مش مفتاح حدا ثاني).
- `LLM_PROVIDER=anthropic` و `ROUTER_MODEL=claude-haiku-5-5` (موجودين جاهزين).
- اترك `AGENT_*_WORKFLOW_ID` فاضيين هلأ، بنعبيهم بالخطوة 2.4.

> ملف `.env` **ممنوع** ينرفع على GitHub (الـ `.gitignore` بيمنعه). لا تنسخ المفاتيح بأي محادثة.

### 2.2 شغّل Docker
```powershell
docker compose up -d
docker compose logs -f n8n     # استنى لحد ما يطلع "Editor is now accessible"
```
افتح http://localhost:5678 وسوّي حساب الـ owner (أول مرة بس).
الأمر بيشغّل Postgres 16 و n8n. جداول الـ Main Agent (`mp.*`) بتنعمل تلقائياً أول مرة من `database/main_agent/init.sql`.

### 2.3 سوّي الـ credential تبع الداتابيس
n8n ← **Credentials** ← Create ← **Postgres**، وسمّيه **بالظبط** `marketpilot_db`:

| الحقل | القيمة |
|---|---|
| Host | `postgres` (اسم الـ service بالـ Docker، مش localhost) |
| Database / User / Password | نفس قيم `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` من `.env` |
| Port | `5432` |
| SSL | **Disable** |

### 2.4 استورد الـ stubs أول، وانسخ الـ IDs
1. n8n ← Workflows ← **Import from file**، واستورد الثلاثة من `n8n/main_agent/agents/`:
   `agent_customer_service_stub.json` و `agent_marketing_stub.json` و `agent_seo_stub.json`.
2. افتح كل واحد: **الـ ID** هو الرقم/الكود بآخر الرابط `.../workflow/<ID>`.
3. حطهم بـ `.env`:
   ```
   AGENT_CS_WORKFLOW_ID=<ID تبع customer_service>
   AGENT_MARKETING_WORKFLOW_ID=<ID تبع marketing>
   AGENT_SEO_WORKFLOW_ID=<ID تبع seo>
   ```
4. أعد تشغيل n8n عشان يقرأ الـ `.env`:
   ```powershell
   docker compose up -d --force-recreate n8n
   ```
   (هاد **بيحافظ** على الداتا. لا تستعمل `docker compose down -v`: بيمسح الداتابيس كلها.)

### 2.5 استورد الـ Router وانشره
1. Import من `n8n/main_agent/router_workflow.json` (اسمه "MarketPilot — Main Agent v0.7 (Claude)").
2. افتح الـ nodes `Log decision` و `Save escalation`: لازم يكونوا على الـ credential `marketpilot_db`. إذا في تحذير، اختاره من القائمة.
3. اضغط **Publish / Activate** (الـ toggle فوق يمين).

### 2.6 جرّب
```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:5678/webhook/main-agent -ContentType "application/json; charset=utf-8" -Body '{"company_id":"00000000-0000-4000-8000-000000000001","channel":"test","message":"بكم الطاولة؟"}' | ConvertTo-Json -Depth 5
```
المتوقع: `agent: customer_service`، و`sub_intent: price_inquiry`، ورد `[STUB]`، وكمان `provider: anthropic`.

### 2.7 ملاحظة Kaspersky (جهاز التطوير بس)
إذا عندك Kaspersky (أو antivirus بيفحص HTTPS) ممكن الـ Router يفشل بخطأ `SELF_SIGNED_CERT_IN_CHAIN` وهو بيكلم `api.anthropic.com`.
الحل: خزّن الـ root certificate تبع الـ antivirus جوّا volume الـ n8n (مثلاً `/home/node/.n8n/kaspersky-root.pem`) وحط بـ `.env`:
```
NODE_EXTRA_CA_CERTS=/home/node/.n8n/kaspersky-root.pem
```
**ما تعطّل فحص الشهادات (TLS verification)، وما تحط هاد المتغير على السيرفر.** إذا ما عندك antivirus هيك، اتركه فاضي.

---

## 3. الـ API

**Endpoint:** `POST http://localhost:5678/webhook/main-agent` (Content-Type: `application/json; charset=utf-8`)

### الطلب
```json
{
  "company_id": "00000000-0000-4000-8000-000000000001",
  "conversation_id": null,
  "channel": "web_chat",
  "source": "customer",
  "message": "بكم الكنباية الزاوية؟",
  "attachments": [],
  "history": [{"role": "agent", "text": "أهلاً فيك"}]
}
```
- مطلوب: `company_id` (UUID، **وموجود بجدول `mp.companies`**) و`channel` (واحد من `whatsapp | instagram | web_chat | dashboard | test`) و`message` (أو attachment).
- اختياري: `request_id` (UUID، بيتولّد إذا ما انبعت) و`conversation_id` (UUID) و`source` (الافتراضي `customer`) و`history` و`attachments`.
- `source: "owner"` **بس** من `channel: dashboard`. أي قناة ثانية بترجع 400.
- الـ Router **ما بيحفظ المحادثة**: إنت المسؤول تبعت `history` (آخر الرسائل) مع كل طلب.
- `channel: "test"` = تجارب وتقييم، ما بتظهر بالـ dashboard.

### الرد
```json
{
  "request_id": "2c1b6d6e-6a3c-4a53-9d6a-0f9d3a1f7b10",
  "conversation_id": null,
  "reply": "[STUB] خدمة العملاء: هذا رد تجريبي، الـ agent الحقيقي لسا ما انربط.",
  "escalated": false,
  "escalation_reason": null,
  "agent": "customer_service",
  "intent": "customer_service",
  "sub_intent": "price_inquiry"
}
```

### أمثلة (الشكل مأخوذ من قسم 9 بالعقد)

**1) شكوى → بتروح للمالك (`escalated: true`)**
```json
{
  "request_id": "…", "conversation_id": null,
  "reply": "شكراً لتواصلك، حوّلنا رسالتك لصاحب المحل وراح يرد عليك بأقرب وقت.",
  "escalated": true, "escalation_reason": "الزبون قدّم شكوى",
  "agent": null, "intent": "escalate", "sub_intent": "complaint"
}
```
**2) تحية → رد جاهز بدون agent**
```json
{
  "request_id": "…", "conversation_id": null,
  "reply": "أهلاً وسهلاً فيك! كيف بقدر أساعدك؟",
  "escalated": false, "escalation_reason": null,
  "agent": null, "intent": "other", "sub_intent": "greeting"
}
```
**3) طلب من المالك (`source: "owner"`, `channel: "dashboard"`)، مثلاً "اعملي بوست عن العرض"**
```json
{
  "request_id": "…", "conversation_id": null,
  "reply": "[STUB] التسويق: هذا رد تجريبي، الـ agent الحقيقي لسا ما انربط.",
  "escalated": false, "escalation_reason": null,
  "agent": "marketing", "intent": "marketing", "sub_intent": "marketing_request"
}
```
**4) طلب غلط → HTTP 400**
```json
{"error": "invalid_request", "details": ["company_id must be a UUID"]}
```

متى بيصير `escalated = true`: الـ Router حوّل للمالك (شكوى، تفصيل، نية شراء، طلب فاتورة/طلب، خصم، ثقة منخفضة)، أو الـ agent رجّع `escalated`/`error`، أو ما رد بـ 30 ثانية، أو `confidence < 0.6`.

---

## 4. الداتابيس (schema `mp`)

### `mp.agent_logs` — صف لكل قرار
| العمود | المعنى |
|---|---|
| `log_id`, `created_at` | رقم الصف والوقت |
| `request_id`, `company_id`, `conversation_id` | هوية الطلب (`conversation_id` ممكن يكون NULL) |
| `channel`, `source`, `customer_id` | من وين، ومين (`customer`/`owner`) |
| `message_text` | نص الرسالة |
| `sub_intent`, `intent` | تصنيف الـ Router، والوجهة **النهائية** |
| `discount_request`, `confidence`, `reason` | علامة الخصم، وثقة الـ Router (0-1)، وسبب قصير بالإنجليزي |
| `routed_to` | `cs_agent` / `marketing_agent` / `seo_agent` / `owner` / `fallback` |
| `agent`, `agent_status` | الـ agent اللي انندهى (NULL إذا ولا واحد)، وحالته |
| `escalated` | انحوّلت للمالك؟ |
| `model`, `prompt_tokens`, `completion_tokens`, `latency_ms` | معلومات الـ LLM، والوقت الكلي |

### `mp.escalations` — الحالات اللي للمالك
| العمود | المعنى |
|---|---|
| `escalation_id`, `created_at`, `resolved_at` | رقم الحالة وأوقاتها |
| `request_id`, `company_id`, `conversation_id`, `channel`, `customer_id` | هوية الطلب |
| `message_text` | رسالة الزبون |
| `trigger` | السبب الداخلي: `discount_request`, `order_confirmation`, `complaint`, `custom_size`, `low_confidence`, `router_escalate`, `agent_error`, `source_not_owner`, `agent_escalated` |
| `escalation_reason` | السبب **بالعربي** (المالك بيقراه) |
| `status` | `open` ← `in_progress` ← `resolved` |
| `owner_note` | ملاحظة المالك |

### 3 queries للـ Dashboard (`$1` = `company_id`)
```sql
-- 1) آخر 50 قرار (بدون ترافيك الاختبار)
SELECT created_at, channel, source, message_text, sub_intent, intent,
       confidence, agent, agent_status, escalated, latency_ms
FROM mp.agent_logs
WHERE company_id = $1 AND channel <> 'test'
ORDER BY created_at DESC
LIMIT 50;

-- 2) الحالات المفتوحة عند المالك
SELECT escalation_id, created_at, channel, message_text, trigger,
       escalation_reason, status
FROM mp.escalations
WHERE company_id = $1 AND channel <> 'test' AND status IN ('open', 'in_progress')
ORDER BY created_at DESC;

-- 3) آخر 7 أيام: عدد الرسائل وكم منها راح للمالك، لكل وجهة
SELECT intent, COUNT(*) AS total, COUNT(*) FILTER (WHERE escalated) AS escalated
FROM mp.agent_logs
WHERE company_id = $1 AND channel <> 'test'
  AND created_at >= now() - interval '7 days'
GROUP BY intent
ORDER BY total DESC;
```
لما المالك يعالج حالة: `UPDATE mp.escalations SET status='resolved', resolved_at=now(), owner_note=$2 WHERE escalation_id=$3 AND company_id=$1;`
(كل query لازم يفلتر على `company_id`: قاعدة مشتركة رقم 2.)

للاتصال بالـ DB من برّا الـ Docker: `localhost:5432`، بنفس بيانات `.env`.

---

## 5. Known limitations (اقرأها قبل ما تعتمد على أي شي)

1. **الـ webhook بدون authentication.** `channel` بيحدده اللي بيرسل، فأي حدا بيعرف الرابط بيقدر يبعت `channel: "dashboard"` و`source: "owner"` ويفتح marketing/seo. **لازم نضيف secret header قبل أي استضافة عامة.** هلأ آمن بس على الجهاز المحلي.
2. **الداتابيس هون Postgres محلي بالـ Docker، مش Supabase.** جداول `mp.*` موجودة بس بهالـ Postgres. لازم نتفق: الـ Dashboard بيقرأ منه مباشرة، أو ننقل `init.sql` لـ Supabase.
3. **`company_id` لازم يكون موجود بـ `mp.companies`.** إذا بعتّ UUID جديد، الرد بيرجع عادي، بس التسجيل بـ `agent_logs`/`escalations` بيفشل بصمت (الداتابيس بترفض الصف، والرد للزبون ما بيتأثر). سجّل كل شركة بـ `mp.companies` أول.
4. **الـ agents stubs.** الردود `[STUB]`. ولما تنربط الـ agents الحقيقية لازم كل واحد يحط `executionTimeout = 30`.
5. **ما في ذاكرة محادثة.** الـ `conversation_id` بيرجع زي ما انبعت (أو `null`)، و`history` لازم يجي من عندك مع كل طلب.
6. **نصوص ثابتة بالكود** (رد الانتظار، رد التحية، أسباب التحويل العربية): مش من `business_profile.tone` لسا (Shared rule 5).
7. **دقة الـ Router:** على dev (30 رسالة) intent ≈ 93% و sub_intent ≈ 83%، بس escalation recall نازل (75%) وتم ضبط الـ prompt على هالـ 30. **الرقم النهائي لسا ما انحسب** على الـ 120 رسالة. ما تعتمدوا عليه كرقم نهائي.
8. **المحتوى المعلّق:** وين بتروح الصور (`media_share`): للـ CS agent أو للمالك لحد ما نضيف vision. وقائمة حالات التحويل النهائية بتنتظر أجوبة صاحب المحل.
9. **الـ Router بيحول كتير للمالك** (حوالي ثلث الرسائل بالـ dev) لأننا مفضّلين نخطئ ناحية التحويل: شكوى ضايعة أسوأ من سؤال سعر غلط.
10. **Groq** خيار للمقارنة بس (`LLM_PROVIDER=groq`): فيه حد 200K token باليوم لكل موديل.
11. أسماء الشركة بـ `init.sql` للشركة التجريبية (`LeMoN Furniture`) بيانات اختبار فقط.

## 6. وين الباقي
- تقييم الـ Router: `eval/main_agent/README.md` (الـ test sets الحقيقية على Drive، مش بالـ repo).
- تفاصيل الـ Router والـ logging: `docs/router_internals.md`.
- ملاحظات المشروع والـ contract snapshot: `n8n/main_agent/CLAUDE.md`.
