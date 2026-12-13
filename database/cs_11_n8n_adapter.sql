-- =====================================================================
-- Adapter بين Supabase و n8n (شغّله بعد 01 و 02)
--
-- عقدة "Supabase Vector Store" بـ n8n (مبنية على LangChain) بتتوقع جدول فيه
-- content + metadata + embedding، و function بترجع id, content, metadata, similarity.
-- فبدل ما نكسر جدول faq الأصلي، عملنا faq_documents مخصص لـ n8n.
-- الـ ingest workflow بيعبيه من 03_faq_seed.csv.
--
-- الأبعاد 1024 = Cohere embed-multilingual-v3.0 (عنده عقدة جاهزة بـ n8n وقوي بالعربي).
-- =====================================================================

create table if not exists faq_documents (
  id        bigserial primary key,
  content   text,          -- "سؤال: ... \nجواب: ..."
  metadata  jsonb,         -- {category, action, policy_key, owner_confirmed, source}
  embedding vector(1024)
);
create index if not exists faq_documents_embedding_idx
  on faq_documents using hnsw (embedding vector_cosine_ops);

create or replace function match_faq_documents(
  query_embedding vector(1024),
  match_count int default 4,
  filter jsonb default '{}'
) returns table (id bigint, content text, metadata jsonb, similarity float)
language sql stable as $$
  select d.id, d.content, d.metadata,
         (1 - (d.embedding <=> query_embedding))::float as similarity
  from faq_documents d
  where d.metadata @> filter
  order by d.embedding <=> query_embedding
  limit match_count;
$$;

alter table faq_documents enable row level security;

-- جدول الذاكرة: عقدة "Postgres Chat Memory" بتعمله لحالها (n8n_chat_histories)،
-- بس لازم الـ Postgres credential يكون Supabase connection string (Session pooler، port 5432).

-- helper: تخزين الدور بخطوة وحدة من n8n
create or replace function log_cs_turn(
  p_conversation_id uuid,
  p_channel text,
  p_customer_ref text,
  p_customer_text text,
  p_agent_reply text,
  p_intent text,
  p_action text,
  p_slots jsonb,
  p_tool_calls jsonb,
  p_guard jsonb,
  p_esc_reason text,
  p_esc_priority text,
  p_esc_summary text
) returns void language plpgsql as $$
begin
  insert into conversations (id, channel, customer_ref, collected_slots, status)
  values (p_conversation_id, p_channel, p_customer_ref, coalesce(p_slots,'{}'),
          case when p_action in ('escalate','answer_then_escalate') then 'escalated' else 'open' end)
  on conflict (id) do update
    set collected_slots = conversations.collected_slots || coalesce(excluded.collected_slots,'{}'),
        status = excluded.status,
        updated_at = now();

  insert into messages (conversation_id, role, content, intent)
  values (p_conversation_id, 'customer', p_customer_text, p_intent);

  insert into messages (conversation_id, role, content, intent, tool_calls, guard_result)
  values (p_conversation_id, 'agent', p_agent_reply, p_intent, p_tool_calls, p_guard);

  if p_action in ('escalate','answer_then_escalate') then
    insert into escalations (conversation_id, reason, priority, summary_ar)
    values (p_conversation_id, coalesce(p_esc_reason,'other'), coalesce(p_esc_priority,'normal'), p_esc_summary);
  end if;
end;
$$;
