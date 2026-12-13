# MarketPilot AI — Agent Contract v1.3

> **الحالة:** v1.3 متفق عليها (تغيير إضافي فقط): إضافة حقل `data` للرد للواجهة (قسم 9). ما تغيّر أي حقل موجود

الصيغة الموحدة بين كل الـ Agents. لازم كل Agent يستقبل ويرجّع بنفس الصيغة بالزبط، حتى يزبط الدمج.

## 1. المدخلات (Main Agent → أي Agent)

```json
{
  "request_id": "uuid",
  "company_id": "uuid",
  "conversation_id": "uuid",
  "channel": "whatsapp | instagram | web_chat | dashboard | test",
  "source": "customer | owner",
  "intent": "customer_service | marketing | seo | escalate | other",
  "sub_intent": "price_inquiry | complaint | ...",
  "discount_request": false,
  "message": "نص الرسالة",
  "attachments": [{"type": "image | shared_post | story_reaction", "url": "..."}],
  "history": [{"role": "customer | agent | owner", "text": "..."}]
}
```

## 2. المخرجات (أي Agent → Main Agent)

```json
{
  "request_id": "uuid",
  "agent": "customer_service | marketing | seo",
  "status": "success | needs_info | escalated | error",
  "reply": "الرد اللي بيوصل للزبون أو للمالك",
  "escalate": false,
  "escalation_reason": null,
  "confidence": 0.0,
  "data": {},
  "sources": ["product:123", "faq:45"]
}
```

## 3. معنى الحقول المهمة

- `status = needs_info`: الـ Agent سأل الزبون سؤال وبيستنى جوابه
- `escalate = true`: لازم يتحوّل لصاحب الشركة، و `escalation_reason` إجباري
- `confidence`: من 0 لـ 1. أقل من 0.6 = الـ Main Agent بيحوّل للمالك
- `sources`: من وين جاب المعلومة، حتى نتأكد إنه ما اخترع
- `data`: نتائج إضافية حسب الـ Agent (تحت)
- `escalate = true` فقط إذا `status = "escalated"`، وعندها `escalation_reason` إجباري **بالعربي** (المالك هو اللي بيقراه)
- `sub_intent` و `discount_request` بتيجي من الـ Router. الـ Agents **ما بيغيّروهم**
- `channel = "test"`: ترافيك تقييم (evaluation)، **ما بيظهر بالـ dashboard**
- `attachments`: كل عنصر `{type, url}`، و`type` واحد من `image` / `shared_post` / `story_reaction`

## 4. شكل `data` لكل Agent

| الـ Agent | `data` |
|---|---|
| Customer Service | `{"lead": {"product", "size", "color", "area", "date"}, "price_range": {"min", "max"}}` |
| Marketing | `{"posts": [{"platform", "caption", "hashtags", "suggested_time"}]}` |
| SEO | `{"platforms": [{"name", "reason", "source"}], "keywords": [], "descriptions": []}` |

## 5. قواعد مشتركة

1. كل Agent = sub-workflow مستقل بـ n8n، اسمه `agent_<name>`. إذا مبني بغير n8n، لازم يكون إله Webhook بيستقبل وبيرجّع نفس الـ JSON
2. كل استعلام على الـ Database بيفلتر على `company_id`
3. ولا معلومة عن شركة معينة جوا الـ prompt أو الكود. كله من `business_profile`
4. أسماء الجداول والحقول بالإنجليزي و `snake_case`
5. الرد للزبون بلغة ولهجة الشركة (من `business_profile.tone`)
6. ممنوع أي Agent ينشر أو يبعت لبرّا. الـ Main Agent بس هو اللي بيبعت
7. أي خطأ: `status = "error"` والتفاصيل بـ `data.error` (`{"error": "..."}`). الـ Main Agent هو اللي بيحوّل للمالك وبيكتب `escalation_reason` بالعربي
8. الـ Agent اللي ما بيرد خلال **30 ثانية** بينعامل كخطأ وبيتحوّل للمالك. كل Agent حقيقي لازم يحط `settings.executionTimeout = 30` بالـ workflow تبعه (الـ Execute Workflow node ما عنده timeout خاص فيه)
9. `marketing` و `seo` بس لما `source = "owner"`
10. أي تعديل على هالملف بيتبلّغ فيه الفريق قبل ما ينعمل
11. `source = "owner"` بينقبل **بس** لما `channel` هو `dashboard` أو `test`. أي قناة ثانية بتبعته بترجع HTTP 400 (حتى ما يقدر زبون على قناة عامة يدّعي إنه المالك ويفتح marketing / seo)

## 6. الأسماء والقيم الثابتة

| الشي | القاعدة | مثال |
|---|---|---|
| الـ intents | القائمة النهائية بس | `customer_service`, `marketing`, `seo`, `escalate`, `other` |
| الـ workflows | `agent_<name>` للـ Agents، `tool_<name>` للأدوات | `agent_cs`, `tool_search_products` |
| الجداول | جمع، إنجليزي، `snake_case` | `products`, `faqs`, `conversations`, `escalations`, `agent_logs` |
| الأعمدة | `snake_case`، والـ id دايماً `<table>_id` | `company_id`, `price_min`, `created_at` |
| القنوات | قيم ثابتة | `whatsapp`, `instagram`, `web_chat`, `dashboard`, `test` |
| التاريخ والوقت | ISO 8601 بتوقيت الأردن | `2026-12-05T14:30:00+03:00` |
| العملة | دايماً `JOD`، والسعر رقم مش نص | `"price_min": 900` |
| اللغة | الردود حسب `business_profile.tone`، والأسماء التقنية بالإنجليزي | — |

## 7. الشغل المشترك

1. **المفاتيح (API keys):** بملف `.env` بس، وممنوع ترفعوه على GitHub
2. **GitHub:** كل واحد بيشتغل على branch باسمه (`feature/<name>`)، وبيدمج بـ Pull Request
3. **المجلدات بالـ repo:** `/n8n` للـ workflows، و`/database` للـ schema، و`/app` للواجهة، و`/eval` للاختبارات، و`/docs` للتوثيق
4. **ممنوع** رفع رسائل الزباين على GitHub
5. **الإصدار:** هاد الملف **v1.3**. أي تعديل بيرفع الرقم (v1.3، v2)، وبينكتب شو تغيّر

## 8. الـ LLM

| الشي | القاعدة |
|---|---|
| المزوّد | **Anthropic** لكل الـ Agents |
| الموديل | موديل واحد للكل: `<model_name>` (بيتعبّى لما نثبّته) |
| المفاتيح | صاحب الرصيد بيعمل API Key منفصل لكل عضو، مع Spend limit |
| بـ n8n | Credential من نوع Anthropic، وكل الـ Agents بتستخدم نفس الموديل |
| الإعدادات | `temperature` منخفضة للـ Routing وخدمة العملاء، والمخرجات JSON حسب القسم 2 |
| التغيير | أي تغيير بالموديل أو المزوّد بموافقة الفريق، وبيتوثق هون |

## 9. الرد للواجهة (Main Agent → Role 5 / الـ UI)

هاد اللي بيرجعه الـ webhook `POST /webhook/main-agent` للـ UI أو الـ dashboard:

```json
{
  "request_id": "uuid",
  "conversation_id": "uuid | null",
  "reply": "النص اللي بينعرض أو بينبعت للزبون",
  "escalated": false,
  "escalation_reason": null,
  "agent": "customer_service | marketing | seo | null",
  "intent": "customer_service | marketing | seo | escalate | other",
  "sub_intent": "price_inquiry | complaint | ...",
  "data": {}
}
```

- `data` (**v1.3**): object، ممكن يكون فاضي. فيه `data` تبع الـ Agent (مثلاً `posts` للـ Marketing، و`lead` / `price_range` للـ CS) لما ينندهى Agent ويكون الـ output سليم و`status != "error"`؛ غير هيك `{}` (خطأ، timeout، output غلط، أو فرع `escalate` / `other`). تفاصيل الأخطاء التقنية ما بتنحط فيه أبداً (بتنسجل بالـ log بس). إضافة فقط — ما بتغيّر أي حقل ثاني
- `intent` = الوجهة **النهائية** بعد قواعد الـ Router (خصم / ثقة منخفضة / القاعدة 9)، مش الـ intent الخام من الـ LLM
- `escalated = true` لما: الـ Router يحوّل للمالك، أو الـ Agent يرجّع `status = "escalated"` أو `"error"`، أو الـ Agent ما رد بـ 30 ثانية أو رجّع output غلط، أو `confidence < 0.6`. وعندها `escalation_reason` بالعربي
- `agent = null` لما ما انندهى أي Agent (`escalate` / `other`)
- `conversation_id` بينرجع زي ما انبعت، و`null` لحد ما Role 5 يبني الـ conversations
- لما `channel = "test"` الرد بيحمل كمان: `router`, `final_intent`, `prompt_tokens`, `completion_tokens`, `latency_ms`, `total_latency_ms`, `model`, `provider` (بيقراهم `eval/main_agent/eval_router.py`). القنوات الحقيقية ما بتاخدهم
- الأخطاء: HTTP 400 `{"error":"invalid_request","details":[...]}` لو الطلب غلط (مثلاً `company_id` مش UUID، أو `channel` مش من القائمة، أو `source = owner` من قناة غير `dashboard`/`test`)

## 10. ملكية الجداول

| الجدول | المسؤول |
|---|---|
| `business_profile`, `conversations`, `messages` | Role 5 |
| `agent_logs`, `escalations` | Role 2 (Main Agent) |
| products / prices | Role 3 |

تفاصيل الـ Router الداخلية (mapping الـ `sub_intent`، الـ logging): `docs/router_internals.md`.

## سجل التغييرات

- **v1.3 (متفق عليها — تغيير إضافي):** إضافة `data` (object، ممكن يكون فاضي) للرد للواجهة (قسم 9). إضافة فقط، ما بتغيّر أي حقل موجود
- **v1.2** (= "Main Agent contract v1.1" اللي اشتغل عليه Role 2): إضافة `sub_intent` و `discount_request` و `channel = test` وشكل `attachments` للمدخلات. القواعد صارت 1-11: القاعدة 7 (الأخطاء) صارت التفاصيل بـ `data.error`، وإضافة 8 (timeout 30 ثانية) و9 (`marketing`/`seo` للمالك بس) و11 (`source = owner` من `dashboard`/`test` بس)، والقاعدة القديمة 8 ("تعديل الملف بيتبلّغ") صارت 10. إضافة قسم 9 (الرد للواجهة) وقسم 10 (ملكية الجداول)

- **v1.1:** إضافة قسم الـ LLM (Anthropic، موديل واحد للكل)
- **v1:** النسخة الأولى
