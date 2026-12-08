# MarketPilot AI — Agent Contract v1

الصيغة الموحدة بين كل الـ Agents. لازم كل Agent يستقبل ويرجّع بنفس الصيغة بالزبط، حتى يزبط الدمج.

## 1. المدخلات (Main Agent → أي Agent)

```json
{
  "request_id": "uuid",
  "company_id": "uuid",
  "conversation_id": "uuid",
  "channel": "whatsapp | instagram | web_chat | dashboard",
  "source": "customer | owner",
  "intent": "customer_service | marketing | seo | escalate | other",
  "message": "نص الرسالة",
  "attachments": [],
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
7. أي خطأ: `status = "error"` والسبب بـ `escalation_reason`
8. أي تعديل على هالملف بيتبلّغ فيه الفريق قبل ما ينعمل

## 6. الأسماء والقيم الثابتة

| الشي | القاعدة | مثال |
|---|---|---|
| الـ intents | القائمة النهائية بس | `customer_service`, `marketing`, `seo`, `escalate`, `other` |
| الـ workflows | `agent_<name>` للـ Agents، `tool_<name>` للأدوات | `agent_cs`, `tool_search_products` |
| الجداول | جمع، إنجليزي، `snake_case` | `products`, `faqs`, `conversations`, `escalations`, `agent_logs` |
| الأعمدة | `snake_case`، والـ id دايماً `<table>_id` | `company_id`, `price_min`, `created_at` |
| القنوات | قيم ثابتة | `whatsapp`, `instagram`, `web_chat`, `dashboard` |
| التاريخ والوقت | ISO 8601 بتوقيت الأردن | `2026-12-05T14:30:00+03:00` |
| العملة | دايماً `JOD`، والسعر رقم مش نص | `"price_min": 900` |
| اللغة | الردود حسب `business_profile.tone`، والأسماء التقنية بالإنجليزي | — |

## 7. الشغل المشترك

1. **المفاتيح (API keys):** بملف `.env` بس، وممنوع ترفعوه على GitHub
2. **GitHub:** كل واحد بيشتغل على branch باسمه (`feature/<name>`)، وبيدمج بـ Pull Request
3. **المجلدات بالـ repo:** `/n8n` للـ workflows، و`/database` للـ schema، و`/app` للواجهة، و`/eval` للاختبارات، و`/docs` للتوثيق
4. **ممنوع** رفع رسائل الزباين على GitHub
5. **الإصدار:** هاد الملف **v1.1**. أي تعديل بيرفع الرقم (v1.2، v2)، وبينكتب شو تغيّر

## 8. الـ LLM

| الشي | القاعدة |
|---|---|
| المزوّد | **Anthropic** لكل الـ Agents |
| الموديل | موديل واحد للكل: `<model_name>` (بيتعبّى لما نثبّته) |
| المفاتيح | صاحب الرصيد بيعمل API Key منفصل لكل عضو، مع Spend limit |
| بـ n8n | Credential من نوع Anthropic، وكل الـ Agents بتستخدم نفس الموديل |
| الإعدادات | `temperature` منخفضة للـ Routing وخدمة العملاء، والمخرجات JSON حسب القسم 2 |
| التغيير | أي تغيير بالموديل أو المزوّد بموافقة الفريق، وبيتوثق هون |

## سجل التغييرات

- **v1.1:** إضافة قسم الـ LLM (Anthropic، موديل واحد للكل)
- **v1:** النسخة الأولى
