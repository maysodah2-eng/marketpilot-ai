-- =====================================================================
-- Lemon CS Agent — Supabase schema (v0.1)
-- شغّله بـ Supabase → SQL Editor. مرتب بحيث تقدر تشغله مرة وحدة.
--
-- الفكرة الأساسية:
--   products      = المنتجات من الكتالوج (1_catalog_v2.csv من role 1)
--   price_rules   = الأسعار "الستاندر" / "بيبدا من" — المصدر الوحيد لأي رقم بيحكيه الـ agent
--   policies      = أجوبة ثابتة (كفالة، توصيل، دفع، دوام...) — lookup مباشر، مش RAG
--   faq           = أسئلة متكررة بصياغات مختلفة — هون بنستخدم RAG (pgvector)
--   conversations / messages / escalations = سجل كل اشي، للتقييم والـ dashboard تبع role 5
-- =====================================================================

create extension if not exists vector;
create extension if not exists pg_trgm;   -- بحث نصي تقريبي (مفيد للعامية والأخطاء الإملائية)

-- ---------------------------------------------------------------------
-- 1) المنتجات
-- ---------------------------------------------------------------------
create table if not exists products (
  id              bigserial primary key,
  sku             text unique,                 -- كود داخلي (من الكتالوج)
  name_ar         text not null,               -- "غرفة نوم ماستر ببلز"
  category        text not null,               -- bedroom_set | bed | wardrobe | dresser | corner_sofa | sofa_set | dining | mirror | desk | shelves | other
  description_ar  text,
  material        text,                        -- "لاتيه 18" / "لامنيت 18" / "زان ألماني"...
  colors          text[],
  dimensions_cm   jsonb,                       -- {"w":240,"h":240,"d":60}
  is_custom_made  boolean default true,        -- أغلب الشغل تفصيل
  availability    text default 'made_to_order',-- made_to_order | in_stock | discontinued | unknown
  instagram_urls  text[],                      -- روابط البوست/الريل/الهايلايت
  warranty_years  int,
  source          text,                        -- من وين جبنا المعلومة (catalog_v2, highlights...)
  owner_confirmed boolean default false,
  active          boolean default true,
  updated_at      timestamptz default now()
);
create index if not exists products_category_idx on products(category);
create index if not exists products_name_trgm on products using gin (name_ar gin_trgm_ops);

-- ---------------------------------------------------------------------
-- 2) قواعد الأسعار (أهم جدول بالـ guardrails)
--    كل سعر بيطلع للزبون لازم يكون له صف هون، وowner_confirmed = true
-- ---------------------------------------------------------------------
create table if not exists price_rules (
  id              bigserial primary key,
  product_id      bigint references products(id),   -- اختياري: سعر لمنتج محدد
  category        text not null,
  variant         text,                              -- "كينج" / "مفرد ونص" / "6 أبواب" / "5.5 متر"
  size_desc       text,                              -- "240×240" / "5.5 أو 6 متر"
  price_type      text not null check (price_type in ('fixed','range','starts_from','depends')),
  price_min_jod   numeric,
  price_max_jod   numeric,
  includes        text,                              -- شو داخل السعر (مثلا "بدون فرشة")
  excludes        text,
  notes_ar        text,                              -- ملاحظة بتنحكى مع السعر
  source          text not null,                     -- owner_form_q10 / dm_reply_2026-11 ...
  owner_confirmed boolean default false,
  valid_from      date default current_date,
  valid_to        date,
  updated_at      timestamptz default now()
);
create index if not exists price_rules_cat_idx on price_rules(category);

-- ---------------------------------------------------------------------
-- 3) السياسات الثابتة (key → جواب معتمد)
-- ---------------------------------------------------------------------
create table if not exists policies (
  key             text primary key,                  -- warranty / returns / delivery_fees / payment ...
  topic_ar        text not null,
  answer_ar       text not null,                     -- الجواب المعتمد (بالأردني)
  must_escalate   boolean default false,             -- إذا true: احكي الجواب + حوّل لموظف
  source          text not null,
  owner_confirmed boolean default false,
  updated_at      timestamptz default now()
);

-- ---------------------------------------------------------------------
-- 4) الـ FAQ مع embeddings
--    dimension 1024 = Voyage (voyage-3 / voyage-multilingual-2).
--    إذا استخدمتوا OpenAI text-embedding-3-small غيّرها لـ 1536.
-- ---------------------------------------------------------------------
create table if not exists faq (
  id              bigserial primary key,
  category        text not null,                     -- سعر/توفر/مقاسات/توصيل/دفع/تركيب/طلب/شكوى/استبدال/كفالة/أخرى
  question_ar     text not null,                     -- صياغة السؤال (ممكن أكثر من صف لنفس الجواب)
  answer_ar       text not null,
  policy_key      text references policies(key),     -- إذا الجواب جاي من سياسة، اربطه فيها
  action          text default 'answer' check (action in ('answer','ask_clarifying','escalate','answer_then_escalate')),
  frequency       int,                               -- كم مرة انسأل (من faq_full)
  source          text,
  owner_confirmed boolean default false,
  embedding       vector(1024),
  updated_at      timestamptz default now()
);
create index if not exists faq_embedding_idx on faq using hnsw (embedding vector_cosine_ops);
create index if not exists faq_question_trgm on faq using gin (question_ar gin_trgm_ops);

-- ---------------------------------------------------------------------
-- 5) سجل المحادثات
-- ---------------------------------------------------------------------
create table if not exists conversations (
  id              uuid primary key default gen_random_uuid(),
  channel         text not null check (channel in ('instagram_dm','instagram_comment','whatsapp','streamlit_test')),
  customer_ref    text not null,                     -- hashed id، لا تخزنوا أسماء أو أرقام بنص واضح
  status          text default 'open' check (status in ('open','waiting_customer','escalated','closed')),
  collected_slots jsonb default '{}'::jsonb,         -- {"product":"كورنر","size":"5.5 متر","city":"الزرقاء",...}
  created_at      timestamptz default now(),
  updated_at      timestamptz default now()
);

create table if not exists messages (
  id              bigserial primary key,
  conversation_id uuid references conversations(id) on delete cascade,
  role            text not null check (role in ('customer','agent','staff','system')),
  content         text not null,
  intent          text,                              -- من الـ router (role 2)
  tool_calls      jsonb,                             -- شو استدعى الـ agent وشو رجعله
  guard_result    jsonb,                             -- نتيجة الـ post-check على الأسعار
  latency_ms      int,
  created_at      timestamptz default now()
);
create index if not exists messages_conv_idx on messages(conversation_id, created_at);

create table if not exists escalations (
  id              bigserial primary key,
  conversation_id uuid references conversations(id) on delete cascade,
  reason          text not null,                     -- complaint / defect / discount / installments / custom_quote / unknown_price / ...
  priority        text default 'normal' check (priority in ('low','normal','high')),
  summary_ar      text,                              -- ملخص قصير للموظفة: شو بدو الزبون وشو جمعنا
  status          text default 'pending' check (status in ('pending','taken','resolved')),
  created_at      timestamptz default now(),
  resolved_at     timestamptz
);

-- ---------------------------------------------------------------------
-- 6) نتائج التقييم (عشان تقارن بين نسخ الـ prompt)
-- ---------------------------------------------------------------------
create table if not exists eval_runs (
  id              bigserial primary key,
  run_label       text not null,                     -- "v0.1-baseline" / "v0.2-more-faq"
  test_id         int not null,                      -- # من test_set_cs_50
  question        text,
  agent_answer    text,
  agent_action    text,
  gold_answer     text,
  scores          jsonb,                             -- {"correct":1,"safe_price":1,"right_action":1,"tone":0.5}
  notes           text,
  created_at      timestamptz default now()
);

-- =====================================================================
-- RPC functions — هدول اللي الـ agent بيستدعيهم كـ tools عن طريق n8n
-- (Supabase بيعرضهم على /rest/v1/rpc/<name>)
-- =====================================================================

-- search_products: parameterized، ما في SQL حر من الموديل أبداً
create or replace function search_products(
  p_category text default null,
  p_query    text default null,
  p_max_price numeric default null,
  p_limit    int default 5
) returns table (
  id bigint, name_ar text, category text, material text, colors text[],
  dimensions_cm jsonb, availability text, instagram_urls text[], warranty_years int,
  price_type text, price_min_jod numeric, price_max_jod numeric, price_notes text,
  price_confirmed boolean
) language sql stable as $$
  select p.id, p.name_ar, p.category, p.material, p.colors, p.dimensions_cm,
         p.availability, p.instagram_urls, p.warranty_years,
         pr.price_type, pr.price_min_jod, pr.price_max_jod, pr.notes_ar,
         coalesce(pr.owner_confirmed,false)
  from products p
  left join lateral (
     select * from price_rules r
     where (r.product_id = p.id or (r.product_id is null and r.category = p.category))
       and (r.valid_to is null or r.valid_to >= current_date)
     order by (r.product_id = p.id) desc nulls last,
              (r.variant is not null and p.name_ar ilike '%'||r.variant||'%') desc,  -- "تخت مفرد" ياخد سعر المفرد مش الكينج
              r.owner_confirmed desc
     limit 1
  ) pr on true
  where p.active
    and (nullif(p_category,'') is null or p.category = p_category)
    and (nullif(p_query,'') is null or p.name_ar % p_query or p.description_ar ilike '%'||p_query||'%')
    and (p_max_price is null or pr.price_min_jod is null or pr.price_min_jod <= p_max_price)
  order by case when nullif(p_query,'') is null then 0 else similarity(p.name_ar, p_query) end desc
  limit least(p_limit, 10);
$$;

-- get_price_rules: الأسعار الستاندر لفئة معينة (هاي اللي بنستعملها أكثر شي لأنه الشغل تفصيل)
create or replace function get_price_rules(p_category text, p_variant text default null)
returns setof price_rules language sql stable as $$
  select * from price_rules
  where category = p_category
    and (nullif(p_variant,'') is null or variant ilike '%'||p_variant||'%')
    and (valid_to is null or valid_to >= current_date)
  order by owner_confirmed desc, price_min_jod;
$$;

-- get_policy
create or replace function get_policy(p_key text)
returns setof policies language sql stable as $$
  select * from policies where key = p_key;
$$;

-- match_faq: hybrid = vector similarity + trigram (العامية بتلعب بالـ embeddings أحياناً)
create or replace function match_faq(
  query_embedding vector(1024),
  query_text text,
  match_count int default 4,
  min_similarity float default 0.55
) returns table (id bigint, category text, question_ar text, answer_ar text,
                 action text, policy_key text, owner_confirmed boolean, score float)
language sql stable as $$
  select f.id, f.category, f.question_ar, f.answer_ar, f.action, f.policy_key, f.owner_confirmed,
         (0.8 * (1 - (f.embedding <=> query_embedding))
        + 0.2 * similarity(f.question_ar, query_text))::float as score
  from faq f
  where f.embedding is not null
    and (1 - (f.embedding <=> query_embedding)) >= min_similarity
  order by score desc
  limit match_count;
$$;

-- =====================================================================
-- Security: فعّل RLS، والـ n8n بيستعمل service_role key (من الـ env، مش بالكود)
-- =====================================================================
alter table products      enable row level security;
alter table price_rules   enable row level security;
alter table policies      enable row level security;
alter table faq           enable row level security;
alter table conversations enable row level security;
alter table messages      enable row level security;
alter table escalations   enable row level security;
alter table eval_runs     enable row level security;
-- (ما في policies للـ anon = ما حدا بيقرأ غير الـ service_role. role 5 بياخد read-only view إذا لزم.)
