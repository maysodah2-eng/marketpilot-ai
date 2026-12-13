-- =====================================================================
-- 15 — مطابقة عقد الفريق v1.2 (شغّله بعد 01 و 02 و 11، ومرة وحدة بس)
--
-- شو بيعمل:
--   1) بيضيف company_id لجداول المعرفة (products, price_rules, policies, faq)
--      وبيعبيه بـ company_id تبع ليمون.  (قاعدة العقد: كل استعلام بيفلتر على company_id)
--   2) بيضيف company_id و faq_id لـ metadata الـ FAQ الموجودة بـ faq_documents
--      (هيك ما بتحتاج تعيد الـ ingest).
--   3) بيبدّل الـ RPC functions بنسخ بتاخد p_company_id إجباري.
--   4) جدول log خاص فينا cs_agent_turns، لأنه حسب العقد:
--      conversations/messages لـ Role 5، و agent_logs/escalations لـ Role 2.
--
-- ⚠️ قبل ما تشغله: بدّل السطر اللي تحت بالـ company_id تبع ليمون المتفق عليه بالفريق
--    (لازم يكون نفس الرقم اللي الـ Main Agent بيبعته). إذا ما بدلته، السكربت بيوقف بخطأ
--    "invalid input syntax for type uuid" وما بيغير إشي.
-- ⚠️ بعد ما تشغله، الـ workflow القديم بيوقف (الـ functions صارت بدها p_company_id)،
--    فاعمل import للـ workflow الجديد n8n_agent_cs.json على طول.
-- =====================================================================

begin;

create temp table _cfg on commit drop as
select '00000000-0000-4000-8000-000000000001'::uuid as company_id;   -- ليمون = الشركة رقم 1

-- ---------- 1) company_id على جداول المعرفة ----------
alter table products    add column if not exists company_id uuid;
alter table price_rules add column if not exists company_id uuid;
alter table policies    add column if not exists company_id uuid;
alter table faq         add column if not exists company_id uuid;

update products    set company_id = (select company_id from _cfg) where company_id is null;
update price_rules set company_id = (select company_id from _cfg) where company_id is null;
update policies    set company_id = (select company_id from _cfg) where company_id is null;
update faq         set company_id = (select company_id from _cfg) where company_id is null;

alter table products    alter column company_id set not null;
alter table price_rules alter column company_id set not null;
alter table policies    alter column company_id set not null;
alter table faq         alter column company_id set not null;

create index if not exists products_company_idx    on products (company_id, category);
create index if not exists price_rules_company_idx on price_rules (company_id, category);
-- نظام لأكثر من شركة: كل شركة إلها سياساتها بنفس الأسماء (warranty, delivery_fees...)،
-- فالمفتاح صار (company_id, key) بدل key لحاله.
alter table faq drop constraint if exists faq_policy_key_fkey;
alter table faq drop constraint if exists faq_policy_fkey;
alter table policies drop constraint if exists policies_pkey;
alter table policies add primary key (company_id, key);
alter table faq add constraint faq_policy_fkey
  foreign key (company_id, policy_key) references policies (company_id, key);
create index if not exists faq_company_idx         on faq (company_id);

-- ---------- 2) metadata الـ FAQ المحمّلة ----------
update faq_documents
set metadata = coalesce(metadata, '{}'::jsonb)
            || jsonb_build_object('company_id', (select company_id from _cfg)::text,
                                  'faq_id', id)
where not (coalesce(metadata, '{}'::jsonb) ? 'company_id');

create index if not exists faq_documents_company_idx on faq_documents ((metadata->>'company_id'));

-- أي FAQ جديدة بتنضاف من الـ ingest بتاخد faq_id لحالها (عشان sources = "faq:<id>")
create or replace function set_faq_doc_id() returns trigger language plpgsql as $$
begin
  new.metadata := coalesce(new.metadata, '{}'::jsonb) || jsonb_build_object('faq_id', new.id);
  return new;
end $$;
drop trigger if exists faq_documents_set_id on faq_documents;
create trigger faq_documents_set_id before insert on faq_documents
  for each row execute function set_faq_doc_id();

-- ---------- 3) RPC functions جديدة (p_company_id إجباري) ----------
drop function if exists search_products(text, text, numeric, int);
drop function if exists get_price_rules(text, text);
drop function if exists get_policy(text);
drop function if exists match_faq(vector, text, int, float);

create or replace function search_products(
  p_company_id uuid,
  p_category   text default null,
  p_query      text default null,
  p_max_price  numeric default null,
  p_limit      int default 5
) returns table (
  id bigint, name_ar text, category text, material text, colors text[],
  dimensions_cm jsonb, availability text, instagram_urls text[], warranty_years int,
  price_type text, price_min_jod numeric, price_max_jod numeric, price_notes text,
  price_confirmed boolean
) language sql stable as $$
  select p.id, p.name_ar, p.category, p.material, p.colors, p.dimensions_cm,
         p.availability, p.instagram_urls, p.warranty_years,
         pr.price_type, pr.price_min_jod, pr.price_max_jod, pr.notes_ar,
         coalesce(pr.owner_confirmed, false)
  from products p
  left join lateral (
     select * from price_rules r
     where r.company_id = p_company_id
       and (r.product_id = p.id or (r.product_id is null and r.category = p.category))
       and (r.valid_to is null or r.valid_to >= current_date)
     order by (r.product_id = p.id) desc nulls last,
              (r.variant is not null and p.name_ar ilike '%'||r.variant||'%') desc,
              r.owner_confirmed desc
     limit 1
  ) pr on true
  where p.company_id = p_company_id
    and p.active
    and (nullif(p_category,'') is null or p.category = p_category)
    and (nullif(p_query,'') is null or p.name_ar % p_query or p.description_ar ilike '%'||p_query||'%')
    and (p_max_price is null or pr.price_min_jod is null or pr.price_min_jod <= p_max_price)
  order by case when nullif(p_query,'') is null then 0 else similarity(p.name_ar, p_query) end desc
  limit least(p_limit, 10);
$$;

create or replace function get_price_rules(p_company_id uuid, p_category text, p_variant text default null)
returns setof price_rules language sql stable as $$
  select * from price_rules
  where company_id = p_company_id
    and category = p_category
    and (nullif(p_variant,'') is null or variant ilike '%'||p_variant||'%')
    and (valid_to is null or valid_to >= current_date)
  order by owner_confirmed desc, price_min_jod;
$$;

create or replace function get_policy(p_company_id uuid, p_key text)
returns setof policies language sql stable as $$
  select * from policies where company_id = p_company_id and key = p_key;
$$;

create or replace function match_faq(
  p_company_id    uuid,
  query_embedding vector(1024),
  query_text      text,
  match_count     int default 4,
  min_similarity  float default 0.55
) returns table (id bigint, category text, question_ar text, answer_ar text,
                 action text, policy_key text, owner_confirmed boolean, score float)
language sql stable as $$
  select f.id, f.category, f.question_ar, f.answer_ar, f.action, f.policy_key, f.owner_confirmed,
         (0.8 * (1 - (f.embedding <=> query_embedding))
        + 0.2 * similarity(f.question_ar, query_text))::float as score
  from faq f
  where f.company_id = p_company_id
    and f.embedding is not null
    and (1 - (f.embedding <=> query_embedding)) >= min_similarity
  order by score desc
  limit match_count;
$$;

-- الـ function اللي بتستعملها عقدة Supabase Vector Store.
-- إذا الـ filter ما فيه company_id ← ما بترجع إشي (أمان: ما في بحث "على كل الشركات").
create or replace function match_faq_documents(
  query_embedding vector(1024),
  match_count int default 4,
  filter jsonb default '{}'
) returns table (id bigint, content text, metadata jsonb, similarity float)
language sql stable as $$
  select d.id, d.content, d.metadata,
         (1 - (d.embedding <=> query_embedding))::float as similarity
  from faq_documents d
  where filter ? 'company_id'
    and d.metadata @> filter
  order by d.embedding <=> query_embedding
  limit match_count;
$$;

-- ---------- 4) log خاص بالـ CS agent ----------
create table if not exists cs_agent_turns (
  cs_agent_turn_id  bigserial primary key,
  company_id        uuid not null,
  request_id        text,
  conversation_id   text,
  channel           text,          -- whatsapp | instagram | web_chat | dashboard | test
  source            text,          -- customer | owner
  sub_intent        text,
  customer_text     text,
  reply             text,
  status            text,          -- success | needs_info | escalated | error
  internal_action   text,          -- answer | ask_clarifying | escalate | answer_then_escalate
  escalate          boolean,
  escalation_reason text,
  confidence        numeric,
  data              jsonb,
  sources           jsonb,
  tool_calls        jsonb,
  guard             jsonb,
  latency_ms        int,
  agent_version     text,
  created_at        timestamptz default now()
);
create index if not exists cs_agent_turns_company_idx on cs_agent_turns (company_id, created_at desc);
alter table cs_agent_turns enable row level security;

create or replace function log_cs_agent_turn(p_turn jsonb)
returns void language sql as $$
  insert into cs_agent_turns (company_id, request_id, conversation_id, channel, source, sub_intent,
    customer_text, reply, status, internal_action, escalate, escalation_reason, confidence,
    data, sources, tool_calls, guard, latency_ms, agent_version)
  values ((p_turn->>'company_id')::uuid, p_turn->>'request_id', p_turn->>'conversation_id',
    p_turn->>'channel', p_turn->>'source', p_turn->>'sub_intent', p_turn->>'customer_text',
    p_turn->>'reply', p_turn->>'status', p_turn->>'internal_action',
    (p_turn->>'escalate')::boolean, p_turn->>'escalation_reason',
    nullif(p_turn->>'confidence','')::numeric, p_turn->'data', p_turn->'sources',
    p_turn->'tool_calls', p_turn->'guard', nullif(p_turn->>'latency_ms','')::int,
    p_turn->>'agent_version');
$$;

commit;

-- فحص سريع بعد التشغيل (لازم كل الأرقام تكون > 0 ما عدا products إذا الكتالوج لسا فاضي):
-- select (select count(*) from price_rules) pr, (select count(*) from policies) pol,
--        (select count(*) from faq_documents where metadata ? 'company_id') faq_docs,
--        (select count(*) from products) products;
