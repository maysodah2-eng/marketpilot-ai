-- =====================================================================
-- 18 — كتالوج منتجات ليمون (45 منتج) + أسعار لكل منتج
--
-- المصدر: lemon_products_owner_confirmed.csv (catalog_v2: ردود المحل بالـ DM + الهايلايت + تأكيد المحل 27/12/2026)
-- شغّله بعد 01 و 02 و 11 و 15. آمن تشغّله أكثر من مرة:
--   المنتجات بتتحدّث حسب sku، وأسعار هالكتالوج بتنمسح وبتنكتب من جديد.
-- owner_confirmed = true بس للمنتجات اللي أكدها المحل (عن طريق نور، 27/12/2026)،
--   حسب عمود owner_confirmed بالملف lemon_products_owner_confirmed.csv.
--   الباقي false، فالـ price guard بيمنع أسعارهم والـ agent بيحوّل للمالك.
-- التحقق: select count(*) from products where company_id = '00000000-0000-4000-8000-000000000001';  → 45
-- =====================================================================
begin;

create temp table _cfg on commit drop as
select '00000000-0000-4000-8000-000000000001'::uuid as company_id;   -- ليمون

-- ---------- 1) المنتجات ----------
-- (بدون ON CONFLICT: الجدول ممكن ما يكون عليه unique على sku، فبنحدّث الموجود وبنضيف الجديد)
create temp table _p (sku text, company_id uuid, name_ar text, category text, material text, colors text[],
  availability text, is_custom_made boolean, warranty_years int, source text, owner_confirmed boolean,
  active boolean, updated_at timestamptz) on commit drop;

insert into _p values
  ('LEM-001', (select company_id from _cfg), 'غرفة نوم ماستر (سرير كينج + كومدينا ٢ + تسريحة مع مراية + خزانة ستاندر)', 'bedroom_set', 'لاتيه 18 (السرير) + لامنيت 18', null, 'made_to_order', true, 4, 'catalog_v2: DM | DM رد المحل 21/11/2026 و23/11/2026 و25/11/2026 + 24/10/2025 للمقاس | highlights #28–#35 (غرف ماستر 3–6)، تطابق محتمل | owner confirmation via Noor, 27/12/2026', true, true, now()),
  ('LEM-002', (select company_id from _cfg), 'غرفة نوم ماستر مع خزانة ٦ أبواب', 'bedroom_set', 'لاتيه 18 + لامنيت 18', null, 'made_to_order', true, 4, 'catalog_v2: DM | DM رد المحل 21/11/2026، 23/11/2026 | highlights #14، #15، #32 (خزانة 6 أبواب فيها قزاز)، تطابق محتمل | owner confirmation via Noor, 27/12/2026', true, true, now()),
  ('LEM-003', (select company_id from _cfg), 'غرفة نوم مع بنش وتسريحة معلقة', 'bedroom_set', null, null, 'made_to_order', true, 4, 'catalog_v2: DM | DM رد المحل 24/11/2026', false, true, now()),
  ('LEM-004', (select company_id from _cfg), 'غرفة نوم مع بنش وخزانة ٤ أبواب', 'bedroom_set', null, null, 'made_to_order', true, 4, 'catalog_v2: DM | DM رد المحل 24/10/2026', false, true, now()),
  ('LEM-005', (select company_id from _cfg), 'غرفة نوم كاملة بسرير مفرد', 'bedroom_set', null, null, 'made_to_order', true, 4, 'catalog_v2: DM | DM رد المحل 21/09/2026', false, true, now()),
  ('LEM-006', (select company_id from _cfg), 'سرير كينج سايز (لحاله)', 'bed', 'لاتيه 18', null, 'made_to_order', true, null, 'catalog_v2: DM | DM رد المحل 21/11/2026، 22/11/2026، 02/10/2026 | highlights #30، #43، #45 (قاعدة بوكس)، تطابق محتمل | owner confirmation via Noor, 27/12/2026', true, true, now()),
  ('LEM-007', (select company_id from _cfg), 'سرير مجوز', 'bed', null, null, 'made_to_order', true, null, 'catalog_v2: DM | DM رد المحل 21/10/2026', false, true, now()),
  ('LEM-008', (select company_id from _cfg), 'سرير مفرد ونص', 'bed', null, null, 'made_to_order', true, null, 'catalog_v2: DM | DM رد المحل 21/10/2026، 22–24/11/2026 | highlights #11 (كابيتونيه وردي)، تطابق محتمل', false, true, now()),
  ('LEM-009', (select company_id from _cfg), 'سرير مفرد', 'bed', null, null, 'made_to_order', true, null, 'catalog_v2: DM | DM رد المحل 22/11/2026، 23/11/2026', false, true, now()),
  ('LEM-010', (select company_id from _cfg), 'سرير مفرد + تواليت + رفوف', 'bedroom_set', null, null, 'made_to_order', true, 4, 'catalog_v2: DM | DM رد المحل 20/11/2026', false, true, now()),
  ('LEM-011', (select company_id from _cfg), 'تواليت / تسريحة مع مراية', 'dresser', null, null, 'made_to_order', true, null, 'catalog_v2: DM | DM رد المحل 22–24/11/2026 | highlights #1، #2، #13، تطابق محتمل | owner confirmation via Noor, 27/12/2026', true, true, now()),
  ('LEM-012', (select company_id from _cfg), 'تسريحة مع كرسي ورفّين', 'dresser', null, null, 'made_to_order', true, null, 'catalog_v2: DM | DM رد المحل 22/11/2026', false, true, now()),
  ('LEM-013', (select company_id from _cfg), 'وحدة ٦ دروج مع مراية', 'shelves', null, null, 'made_to_order', true, null, 'catalog_v2: DM | DM رد المحل 22/11/2026 | highlights #37 (وحدة أدراج + مراية أرضية)، تطابق محتمل', false, true, now()),
  ('LEM-014', (select company_id from _cfg), 'كرسي تسريحة', 'dresser', null, null, 'unknown', false, null, 'catalog_v2: DM | DM رد المحل 24/11/2026 | highlights #13 (كرسي تيدي صدفة)، تطابق محتمل', false, true, now()),
  ('LEM-015', (select company_id from _cfg), 'وحدة أدراج', 'shelves', null, null, 'unknown', false, null, 'catalog_v2: DM | DM رد المحل 24/11/2026 | highlights #1، #37، تطابق محتمل', false, true, now()),
  ('LEM-016', (select company_id from _cfg), 'كومدينا', 'shelves', null, null, 'unknown', false, null, 'catalog_v2: DM | DM رد المحل 20/11/2026 | highlights #39، #41، #42 (إلهام على الأغلب)', false, true, now()),
  ('LEM-017', (select company_id from _cfg), 'رف حائط', 'shelves', null, null, 'unknown', false, null, 'catalog_v2: DM | DM رد المحل 23/11/2026', false, true, now()),
  ('LEM-018', (select company_id from _cfg), 'خزانة', 'wardrobe', null, null, 'made_to_order', true, null, 'catalog_v2: DM | DM رد المحل 24/11/2026، 18/09/2026 | highlights #14–#18، #36', false, true, now()),
  ('LEM-019', (select company_id from _cfg), 'كورنر حرف L مع مفردة', 'corner_sofa', null, null, 'made_to_order', true, 3, 'catalog_v2: DM | DM رد المحل 21/11/2026، 23/11/2026، 24/11/2026 | owner confirmation via Noor, 27/12/2026', true, true, now()),
  ('LEM-020', (select company_id from _cfg), 'كورنر (بدون مفردة)', 'corner_sofa', null, null, 'made_to_order', true, 3, 'catalog_v2: DM | DM رد المحل 20/11/2026، 22/11/2026، 24/11/2026 | highlights #19، #20، #21، #23 | owner confirmation via Noor, 27/12/2026', true, true, now()),
  ('LEM-021', (select company_id from _cfg), 'طقم كنب ضيوف (ثلاثية + ثنائية + مفردتين)', 'sofa_set', 'خشب سويد + إسفنج دانلوب', null, 'made_to_order', true, 3, 'catalog_v2: DM | DM رد المحل 10/07/2026، 24/11/2026 | highlights #10 (كنبتين + كرسيين)، تطابق محتمل قوي | owner confirmation via Noor, 27/12/2026', true, true, now()),
  ('LEM-022', (select company_id from _cfg), 'كنبة', 'sofa_set', null, null, 'unknown', false, 3, 'catalog_v2: DM | DM رد المحل 22/11/2026', false, true, now()),
  ('LEM-023', (select company_id from _cfg), 'كنبة ثنائية', 'sofa_set', null, null, 'unknown', false, 3, 'catalog_v2: DM | DM رد المحل 16/05/2026 (قديم نسبياً)', false, true, now()),
  ('LEM-024', (select company_id from _cfg), 'مفردة/كرسي «وردة» مع بفة', 'sofa_set', null, null, 'unknown', false, 3, 'catalog_v2: DM | DM رد المحل 22/11/2026، 23/11/2026 | highlights #50، #51 (كرسي «وردة» مع بفة بنفس الشكل، صور إلهام على الأغلب)، **تطابق قوي بالاسم والشكل**', false, true, now()),
  ('LEM-025', (select company_id from _cfg), 'سفرة ٦ كراسي', 'dining', 'وجه الطاولة لاتيه 18 أندونيسي، الكراسي زان ألماني', null, 'made_to_order', true, 3, 'catalog_v2: DM | DM رد المحل 24/11/2026، 20/11/2026 | highlights #5، #6 (6 كراسي)، تطابق محتمل | owner confirmation via Noor, 27/12/2026', true, true, now()),
  ('LEM-026', (select company_id from _cfg), 'سفرة ٨ كراسي', 'dining', 'وجه الطاولة لاتيه 18 أندونيسي، الكراسي زان ألماني', null, 'made_to_order', true, 3, 'catalog_v2: DM | DM رد المحل 13/07/2026 | owner confirmation via Noor, 27/12/2026', true, true, now()),
  ('LEM-027', (select company_id from _cfg), 'مكتب', 'desk', null, null, 'unknown', false, null, 'catalog_v2: DM | DM رد المحل 24/11/2026 | highlights #46–#48 (إلهام على الأغلب)', false, true, now()),
  ('LEM-028', (select company_id from _cfg), 'مراية', 'mirror', null, null, 'unknown', false, null, 'catalog_v2: DM | DM رد المحل 21/11/2026', false, true, now()),
  ('LEM-029', (select company_id from _cfg), 'طاولات وسط / طاولات', 'other', null, null, 'in_stock', false, null, 'catalog_v2: DM | DM رد المحل 24/11/2026، 20/11/2026 | owner confirmation via Noor, 27/12/2026', true, true, now()),
  ('LEM-030', (select company_id from _cfg), 'كراسي مكتب', 'other', null, null, 'not_offered', false, null, 'catalog_v2: DM | DM رد المحل 24/11/2026', false, false, now()),
  ('LEM-031', (select company_id from _cfg), 'سجاد/مفروشات', 'other', null, null, 'not_offered', false, null, 'catalog_v2: DM | DM رد المحل 24/11/2026', false, false, now()),
  ('LEM-032', (select company_id from _cfg), 'تخت «ببلز» (إطار بوكليه منفّخ + راسية خطوط أو مموّجة)', 'bed', 'بوكليه/تيدي', array['كريمي','أبيض','بيج','greige']::text[], 'made_to_order', true, null, 'catalog_v2: Highlights + DM | highlights Highlights #28، #30، #32، #33، #34، #45 + DM', false, true, now()),
  ('LEM-033', (select company_id from _cfg), 'تخت تشسترفيلد كابيتونيه', 'bed', 'قطيفة', array['taupe']::text[], 'made_to_order', true, null, 'catalog_v2: Highlights | highlights #44', false, true, now()),
  ('LEM-034', (select company_id from _cfg), 'تخت براسية مستديرة + قاعدة بوكس', 'bed', 'قماش', array['بيج']::text[], 'made_to_order', true, null, 'catalog_v2: Highlights + DM | highlights #43', false, true, now()),
  ('LEM-035', (select company_id from _cfg), 'Dressing room (دريسنج روم)', 'wardrobe', 'لامنيت + قزاز + LED', array['taupe','أسود','قزاز مدخّن']::text[], 'made_to_order', true, null, 'catalog_v2: Highlights + DM | highlights #25، #26، #27', false, true, now()),
  ('LEM-036', (select company_id from _cfg), 'خزانة بأبواب قزاز مدخّن + LED', 'wardrobe', 'لامنيت + قزاز', array['أبيض','taupe','greige','أسود/ذهبي']::text[], 'made_to_order', true, null, 'catalog_v2: Highlights + DM | highlights #14، #15، #17، #28، #29، #32، #34، #35', false, true, now()),
  ('LEM-037', (select company_id from _cfg), 'خزانة بأبواب سحّاب + مراية', 'wardrobe', 'لامنيت + مراية', array['رمادي فاتح']::text[], 'made_to_order', true, null, 'catalog_v2: Highlights + DM | highlights #36', false, true, now()),
  ('LEM-038', (select company_id from _cfg), 'خزانة نيو كلاسيك بأبواب مقوّسة', 'wardrobe', null, array['أبيض','أوك']::text[], 'in_stock', false, null, 'catalog_v2: Highlights | highlights #18', false, true, now()),
  ('LEM-039', (select company_id from _cfg), 'كورنر L بوكليه بمقاعد مقسّمة', 'corner_sofa', 'بوكليه', array['أبيض','أوف وايت']::text[], 'made_to_order', true, 3, 'catalog_v2: Highlights + DM | highlights #19، #23', false, true, now()),
  ('LEM-040', (select company_id from _cfg), 'كورنر U مع شيزلونج', 'corner_sofa', 'قماش', array['رمادي','أزرق']::text[], 'made_to_order', true, 3, 'catalog_v2: Highlights | highlights #20', false, true, now()),
  ('LEM-041', (select company_id from _cfg), 'كنبة منحنية (curved/kidney)', 'sofa_set', 'قماش ناعم', array['بيج فاتح']::text[], 'made_to_order', true, 3, 'catalog_v2: Highlights + DM | highlights #7، #9', false, true, now()),
  ('LEM-042', (select company_id from _cfg), 'كرسي دائري (barrel)', 'sofa_set', 'قماش محبّب', array['بني']::text[], 'made_to_order', true, 3, 'catalog_v2: Highlights + DM | highlights #10، #49', false, true, now()),
  ('LEM-043', (select company_id from _cfg), 'تسريحة هوليوود بإضاءة لمبات', 'dresser', 'قزاز + لامنيت', array['أبيض']::text[], 'made_to_order', true, null, 'catalog_v2: Highlights + DM | highlights #2، #13', false, true, now()),
  ('LEM-044', (select company_id from _cfg), 'مراية أرضية طويلة', 'mirror', null, array['أبيض','أسود']::text[], 'unknown', false, null, 'catalog_v2: Highlights + DM | highlights #12، #37', false, true, now()),
  ('LEM-045', (select company_id from _cfg), 'وحدة تلفزيون معلّقة (Tv unit)', 'other', null, array['أبيض+ذهبي','جوزي']::text[], 'made_to_order', true, null, 'catalog_v2: Highlights + DM | highlights #52، #53 (إلهام على الأغلب)', false, true, now());

update products p set
  name_ar = x.name_ar, category = x.category, material = x.material, colors = x.colors,
  availability = x.availability, is_custom_made = x.is_custom_made, warranty_years = x.warranty_years,
  source = x.source, owner_confirmed = x.owner_confirmed, active = x.active, updated_at = now()
from _p x
where p.sku = x.sku and p.company_id = x.company_id;

insert into products (sku, company_id, name_ar, category, material, colors, availability, is_custom_made, warranty_years, source, owner_confirmed, active, updated_at)
select x.sku, x.company_id, x.name_ar, x.category, x.material, x.colors, x.availability, x.is_custom_made, x.warranty_years, x.source, x.owner_confirmed, x.active, now()
from _p x
where not exists (select 1 from products p where p.sku = x.sku and p.company_id = x.company_id);

-- ---------- 2) أسعار لكل منتج (price_rules مربوطة بـ product_id) ----------
delete from price_rules
where source like 'catalog_v2:%'
  and company_id = (select company_id from _cfg);

insert into price_rules (company_id, product_id, category, price_type, price_min_jod, price_max_jod, notes_ar, source, owner_confirmed)
select (select company_id from _cfg), p.id, p.category, v.price_type, v.pmin, v.pmax, v.notes, v.src, v.conf
from (values
  ('LEM-001', 'starts_from', 900::numeric, null::numeric, 'غرف الماستر بتبدا من 900.', 'catalog_v2: LEM-001 dm_reply 2026-12-27', true),
  ('LEM-002', 'fixed', 1250::numeric, 1250::numeric, null, 'catalog_v2: LEM-002 dm_reply 2026-12-27', true),
  ('LEM-003', 'fixed', 1350::numeric, 1350::numeric, null, 'catalog_v2: LEM-003 dm_reply 2026-11-24', false),
  ('LEM-004', 'fixed', 1100::numeric, 1100::numeric, null, 'catalog_v2: LEM-004 dm_reply 2026-10-24', false),
  ('LEM-005', 'fixed', 950::numeric, 950::numeric, null, 'catalog_v2: LEM-005 dm_reply 2026-09-21', false),
  ('LEM-006', 'range', 250::numeric, 400::numeric, 'بين 250 و400 حسب الموديل. إضافة الهيدروليك 50 دينار.', 'catalog_v2: LEM-006 dm_reply 2026-12-27', true),
  ('LEM-010', 'fixed', 360::numeric, 360::numeric, 'الكرسي لحاله 90.', 'catalog_v2: LEM-010 dm_reply 2026-11-20', false),
  ('LEM-011', 'starts_from', 150::numeric, null::numeric, 'بتبدا من 150، والسعر بيختلف حسب الموديل.', 'catalog_v2: LEM-011 dm_reply 2026-12-27', true),
  ('LEM-012', 'fixed', 410::numeric, 410::numeric, null, 'catalog_v2: LEM-012 dm_reply 2026-11-22', false),
  ('LEM-013', 'fixed', 175::numeric, 175::numeric, null, 'catalog_v2: LEM-013 dm_reply 2026-11-22', false),
  ('LEM-014', 'fixed', 90::numeric, 90::numeric, null, 'catalog_v2: LEM-014 dm_reply 2026-11-24', false),
  ('LEM-015', 'fixed', 100::numeric, 100::numeric, null, 'catalog_v2: LEM-015 dm_reply 2026-11-24', false),
  ('LEM-016', 'fixed', 50::numeric, 50::numeric, null, 'catalog_v2: LEM-016 dm_reply 2026-11-20', false),
  ('LEM-017', 'fixed', 35::numeric, 35::numeric, null, 'catalog_v2: LEM-017 dm_reply 2026-11-23', false),
  ('LEM-018', 'depends', null::numeric, null::numeric, 'السعر حسب القياس والموديل (انذكر 700 لموديل معيّن).', 'catalog_v2: LEM-018 dm_reply 2026-11-24', false),
  ('LEM-019', 'depends', null::numeric, null::numeric, 'السعر بيختلف حسب القياس والموديل.', 'catalog_v2: LEM-019 dm_reply 2026-12-27', true),
  ('LEM-020', 'starts_from', 550::numeric, null::numeric, 'الكورنرات بتبدا من 550، والسعر حسب القياس.', 'catalog_v2: LEM-020 dm_reply 2026-12-27', true),
  ('LEM-021', 'starts_from', 850::numeric, null::numeric, null, 'catalog_v2: LEM-021 dm_reply 2026-12-27', true),
  ('LEM-022', 'fixed', 175::numeric, 175::numeric, null, 'catalog_v2: LEM-022 dm_reply 2026-11-22', false),
  ('LEM-023', 'fixed', 350::numeric, 350::numeric, null, 'catalog_v2: LEM-023 dm_reply 2026-05-16', false),
  ('LEM-024', 'fixed', 300::numeric, 300::numeric, 'بدون بفة 250.', 'catalog_v2: LEM-024 dm_reply 2026-11-23', false),
  ('LEM-025', 'fixed', 450::numeric, 450::numeric, null, 'catalog_v2: LEM-025 dm_reply 2026-12-27', true),
  ('LEM-026', 'fixed', 600::numeric, 600::numeric, null, 'catalog_v2: LEM-026 dm_reply 2026-12-27', true),
  ('LEM-027', 'fixed', 175::numeric, 175::numeric, 'ما بنوفّر كراسي مكتب.', 'catalog_v2: LEM-027 dm_reply 2026-11-24', false),
  ('LEM-028', 'fixed', 50::numeric, 50::numeric, null, 'catalog_v2: LEM-028 dm_reply 2026-11-21', false),
  ('LEM-032', 'depends', null::numeric, null::numeric, 'السعر حسب الباكج والقياس.', 'catalog_v2: LEM-032', false),
  ('LEM-034', 'range', 355::numeric, 400::numeric, '355 بدون هيدروليك، 400 مع هيدروليك.', 'catalog_v2: LEM-034', false),
  ('LEM-035', 'depends', null::numeric, null::numeric, 'السعر حسب القياس والتصميم.', 'catalog_v2: LEM-035', false),
  ('LEM-036', 'depends', null::numeric, null::numeric, 'انذكر 6 أبواب 450 و4 أبواب 350، والسعر حسب القياس.', 'catalog_v2: LEM-036', false),
  ('LEM-039', 'depends', null::numeric, null::numeric, 'الكورنرات بين 550 و1000 حسب القياس.', 'catalog_v2: LEM-039', false),
  ('LEM-042', 'depends', null::numeric, null::numeric, 'المفردات بين 250 و300.', 'catalog_v2: LEM-042', false),
  ('LEM-043', 'fixed', 250::numeric, 250::numeric, 'الإضاءة إضافة 5 دنانير.', 'catalog_v2: LEM-043', false),
  ('LEM-044', 'range', 35::numeric, 50::numeric, 'حسب القياس.', 'catalog_v2: LEM-044', false)
) as v(sku, price_type, pmin, pmax, notes, src, conf)
join products p on p.sku = v.sku and p.company_id = (select company_id from _cfg);

commit;

-- فحص سريع بعد التشغيل:
-- select count(*) from products where company_id = '00000000-0000-4000-8000-000000000001';                 -- 45
-- select count(*) filter (where owner_confirmed) as confirmed, count(*) from price_rules where source like 'catalog_v2:%';  -- 10 / 33
