// =====================================================================
// Price post-check — n8n "Code" node (JavaScript), بيشتغل بعد رد الـ agent وقبل الإرسال
//
// الفكرة: الـ prompt لحاله مش ضمانة. هاد الفحص بيطلع كل رقم بالرد،
// وبيتأكد إنه موجود بنتائج الأدوات اللي رجعت بهالدورة (مؤكدة من صاحب المحل).
// إذا لقى رقم "مخترع" → بيستبدل الرد بسؤال توضيحي/تحويل، وبيسجّل السبب.
//
// المدخلات المتوقعة من الـ nodes اللي قبل:
//   $json.agent_output  = JSON اللي رجعه Claude (reply, action, prices_quoted...)
//   $json.tool_results  = array من نتائج الأدوات بهالدورة [{tool, rows:[...]}, ...]
// =====================================================================

const AR_DIGITS = { '٠':'0','١':'1','٢':'2','٣':'3','٤':'4','٥':'5','٦':'6','٧':'7','٨':'8','٩':'9','٫':'.' };
const normalizeDigits = s => s.replace(/[٠-٩٫]/g, d => AR_DIGITS[d]);

const out = $json.agent_output || {};
const reply = normalizeDigits(out.reply || '');
const toolResults = $json.tool_results || [];

// 1) الأرقام المسموحة: كل رقم بنتائج الأدوات (أسعار مؤكدة + رسوم توصيل + سنين كفالة + قياسات)
const allowed = new Set();
const addNumbersFrom = txt => (normalizeDigits(String(txt)).match(/\d+(?:\.\d+)?/g) || []).forEach(n => allowed.add(Number(n)));

for (const tr of toolResults) {
  for (const row of (tr.rows || [])) {
    const confirmed = row.owner_confirmed ?? row.price_confirmed ?? false;
    if (!confirmed) continue;                       // أرقام غير مؤكدة ممنوعة
    ['price_min_jod','price_max_jod'].forEach(k => row[k] != null && allowed.add(Number(row[k])));
    ['answer_ar','notes_ar','size_desc','variant','includes'].forEach(k => row[k] && addNumbersFrom(row[k]));
    if (row.dimensions_cm) addNumbersFrom(JSON.stringify(row.dimensions_cm));
    if (row.warranty_years != null) allowed.add(Number(row.warranty_years));
  }
}
// أرقام كتبها الزبون نفسه (مثلاً قياس غرفته) مسموح نعيدها
addNumbersFrom($json.customer_message || '');

// 2) الأرقام اللي "شكلها سعر" بالرد: رقم جنبه دينار/JD/JOD، أو أي رقم >= 20
const moneyRe = /(\d+(?:\.\d+)?)\s*(?:دينار|د\.?أ|JD|JOD)|(?:دينار|JD|JOD)\s*(\d+(?:\.\d+)?)/gi;
const suspicious = new Set();
let m;
while ((m = moneyRe.exec(reply)) !== null) suspicious.add(Number(m[1] || m[2]));
(reply.match(/\d+(?:\.\d+)?/g) || []).map(Number).filter(n => n >= 20).forEach(n => suspicious.add(n));

const unsupported = [...suspicious].filter(n => !allowed.has(n));

// 3) فحص مواعيد التسليم (ممنوعة حسب صاحب المحل)
const timingRe = /(خلال|بعد|بياخد|بتاخد|بدها|بدو)\s*\d+\s*(يوم|أيام|ايام|اسبوع|أسبوع|اسابيع)/;
const mentionsTiming = timingRe.test(reply);

let final = out;
let blocked = false;
const reasons = [];
if (unsupported.length) { blocked = true; reasons.push(`unsupported_numbers:${unsupported.join(',')}`); }
if (mentionsTiming)      { blocked = true; reasons.push('delivery_timing_mentioned'); }

if (blocked) {
  final = {
    ...out,
    reply: 'أهلين! عشان أعطيك معلومة دقيقة، خليني أتأكدلك من الموظفة وبترجعلك 🌿',
    action: 'escalate',
    escalation_reason: 'unknown_answer',
  };
}

return [{ json: { ...$json, final_output: final, guard_result: { blocked, reasons, allowed: [...allowed], found: [...suspicious] } } }];
