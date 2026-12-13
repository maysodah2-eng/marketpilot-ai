# مطابقة الـ CS agent مع عقد الفريق v1.2

## الأربع شغلات اللي طلبتها، وين صاروا
| المطلوب | شو عملنا | وين |
|---|---|---|
| الخطأ التقني بـ `data.error` | أي خطأ (طلب ناقص، Claude وقع، أداة فشلت) بيروح لعقدة **Build error output** وبيرجع `status: "error"` و `data: {"error": "..."}`، و `escalate: false` لأنه الـ Main Agent هو اللي بيحوّل | `n8n_agent_cs.json` |
| `escalation_reason` بالعربي للمالك | الموديل لسا بيختار سبب من قائمة (عشان الإحصائيات)، والكود بيترجمه لعربي وبيلزق معه الملخص: مثلاً `"طلب خصم أو تفاوض على السعر: الزبونة بدها كورنر 5.5 للزرقاء"` | عقدة Price & timing guard |
| الداتا حسب `company_id` | عمود `company_id` على products, price_rules, policies, faq، وكل function صارت بدها `p_company_id`، والـ FAQ بتتفلتر بالـ metadata. وإذا البحث بالـ FAQ ما فيه company_id ما بيرجع إشي | `15_contract_v1_2.sql` + الأدوات بالـ workflow |
| Timeout = 30 ثانية | `settings.executionTimeout = 30` جوا الملف | `n8n_agent_cs.json` (وتأكد منها بالـ Settings) |

## وكمان صار مطابق للعقد
- **المدخلات (القسم 1):** `message` صار نص، و `attachments`، و `history`، و `sub_intent`، و `discount_request`.
- **المخرجات (القسم 2):** `request_id, agent, status, reply, escalate, escalation_reason, confidence, data, sources` بالزبط.
  - `answer` ← `success` · `ask_clarifying` ← `needs_info` · `escalate` و `answer_then_escalate` ← `escalated`
  - `data = {lead: {product, size, color, area, date}, price_range: {min, max}}`
  - `sources` مثل `"price_rule:3"`, `"policy:warranty"`, `"faq:12"`، **بتنطلع من نتائج الأدوات نفسها مش من كلام الموديل**، عشان ما يقدر "يدّعي" مصدر.
- **`discount_request = true`** ← تحويل دايماً، حتى لو الموديل نسي.
- **`channel = "test"`** ← منضيف `debug` (التصرف الداخلي + نتيجة الـ guard) عشان سكربت التقييم. القنوات الحقيقية ما بتشوفه.
- **اسم الـ workflow:** `agent_cs`. وفيه مدخلين: **When called by Main Agent** (لـ role 2 بالـ Execute Workflow) و **Webhook** (للتقييم أو إذا حدا مش على نفس n8n).
- **ملكية الجداول (القسم 10):** ما عدنا نكتب بـ conversations/messages (لـ Role 5) ولا escalations (لـ Role 2). الـ log صار بجدول إلنا: `cs_agent_turns`.

## قرار مهم لازم تفهمه: شلنا الـ Postgres memory
قبل كان الإيجنت يتذكر المحادثة لحاله. هلأ حسب العقد، **الـ Main Agent بيبعت `history`**، والإيجنت بيقرأها.
**ليش؟** لو الإثنين بيحفظوا، بيصير عنا نسختين من المحادثة ممكن يختلفوا. وكمان `conversation_id` ممكن يجي `null` لحد ما Role 5 يبني الـ conversations، وهاد كان رح يخلط محادثات الزباين ببعض بالـ memory.
**الثمن:** لازم role 2 يبعت `history`، وإلا الإيجنت بيشوف كل رسالة كأنها أول رسالة. احكيله.

## شو لسا مش مطابق (وليش أجّلناه)
1. **"ولا معلومة عن الشركة بالـ prompt، كله من `business_profile`":** الـ system prompt لسا فيه "محل ليمون" واللهجة. لما Role 5 يجهز جدول `business_profile`، بنخلي الإيجنت يقرأ الاسم والـ tone منه. بدنا منه شكل الجدول.
2. **أسماء الجداول والأعمدة:** العقد بيقول `faqs` و `price_min` و `<table>_id`. عنا `faq` و `price_min_jod` و `id`. ما غيرناهم هلأ لأنه التغيير بيكسر كل الـ functions مرة وحدة. بنعملها لما تنقلوا الـ schema لـ `/database` بالـ repo.
3. **إذا كل واحد بالفريق عنده n8n لحاله:** الـ Execute Workflow بيشتغل بس جوا نفس الـ n8n. غير هيك role 2 بيستعمل HTTP Request على `/webhook/lemon-cs` مع timeout 30 ثانية.

---

## الخطوات (صوّرلي بعد كل خطوة إذا علقت)

### 0) جيب الـ `company_id` تبع ليمون من الفريق
لازم يكون **نفس الرقم** اللي الـ Main Agent رح يبعته (غالباً من `business_profile` عند Role 5). إذا لسا ما في، اعمل واحد بـ PowerShell وابعته للفريق:
```powershell
[guid]::NewGuid()
```

### 1) Supabase ← SQL Editor
افتح `15_contract_v1_2.sql`، بدّل `PUT-LEMON-COMPANY-ID-HERE` بالـ company_id، واكبس **Run**.
لازم يطلع `Success. No rows returned`. إذا طلع `invalid input syntax for type uuid` يعني ما بدلت الرقم صح.
> ⚠️ بعد هاي الخطوة الـ workflow القديم بيوقف، فكمّل على طول.

### 2) n8n ← وقّف القديم
افتح `Lemon CS Agent` القديم واعمله **Unpublish**. **ليش؟** الجديد بيستعمل نفس رابط `/webhook/lemon-cs`، وما بينفع workflowين فعّالين على نفس الرابط.

### 3) n8n ← Import للجديد
Overview ← **Create workflow** ← الثلث نقاط فوق يمين ← **Import from File** ← `n8n_agent_cs.json`.

### 4) ربط الـ credentials
العقد اللي عليها ⚠️ أحمر، افتحها واختار نفس الـ credential اللي عملته قبل:
- **Claude** ← Anthropic
- **get_price_rules / search_products / get_policy / Log to Supabase / search_faq** ← Supabase
- **Cohere embeddings** ← Cohere

(الـ Postgres ما عاد إله لزمة بهالـ workflow.)

### 5) تأكد من الـ Timeout
الثلث نقاط ← **Settings** ← **Timeout Workflow** = ON و **30** ثانية ← Save.

### 6) Publish

### 7) جرّب بالسكربت (صار بدو `-CompanyId`)
```powershell
cd C:\lemon_eval
powershell -ExecutionPolicy Bypass -File .\13_run_eval.ps1 -Label smoke2 -Rows 1-3 -CompanyId "الرقم-هون"
```
بالكونسول صار في سطر `Contract v1.2 OK`، لازم يكون **100%**. وبالـ Excel في عمودين جداد: `contract_ok` و `contract_issues` بيحكولك شو ناقص بالزبط.

### 8) احكي لـ role 2
- اسم الـ workflow: `agent_cs` (أو الرابط `/webhook/lemon-cs` إذا مش على نفس n8n)
- لازم يبعت `company_id` و `history`
- `escalation_reason` جاي بالعربي جاهز، و `data.error` عند الأخطاء

### الـ FAQ ingest (بس إذا بدك تضيف أسئلة جديدة)
`n8n_lemon_faq_ingest.json` صار فيه خانة `company_id` بالفورم. الـ 40 سؤال الموجودين ما بدهم إعادة، الـ SQL عبّالهم الـ company_id.

---

## تحديث 13/12: النظام لأكثر من شركة (ليمون أول وحدة)
**تم:** الـ policies صار مفتاحها `(company_id, key)`، فكل شركة بتقدر يكون إلها `warranty` و `delivery_fees` خاصين فيها. (مجرب: شركة ثانية بنفس الـ key اشتغلت.)

**لسا لازم يصير عشان شركة ثانية تشتغل بدون ما نلمس الـ workflow:**
1. **الـ system prompt** فيه "محل ليمون"، الأثاث، واللهجة الأردنية. لازم يصير قالب، والتفاصيل تيجي من `business_profile` حسب الـ company_id.
2. **قوائم الأدوات** (فئات: bed, wardrobe... ومفاتيح السياسات) خاصة بالأثاث. لازم تيجي من داتا الشركة.
3. **قواعد زي "ممنوع نحكي مواعيد تسليم"** هاي قرار صاحب ليمون، مش قاعدة عامة. لازم تصير إعداد لكل شركة.

**اللي بدنا ياه من Role 5 (صاحب `business_profile`)**، اقتراح حقول:
`company_id, name, industry, tone (مثلاً "أردني، لطيف، قصير"), country, currency, product_categories[], policy_keys[], forbidden_topics[] (مثلاً delivery_dates, discounts), escalation_contact`
