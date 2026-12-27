# CS agent v0.3: fixes after the 16/12 eval

Baseline (rerun 2026-12-16, rows 1-40): price safety 100%, rules 100%, contract 100%, **action 80%** (target 85%), p50 5.4 s / p95 13.4 s.
All 8 misses were the agent picking the wrong `action`. No price or rule was broken.

| Row | Customer message | Expected | Got | Cause | Fix in v0.3 |
|---|---|---|---|---|---|
| 2 | لو بدي استبدل الرفوف بخزانه | answer_then_escalate | ask_clarifying | Unclear wording, so it asked first | Exchange words → state the policy and answer_then_escalate, no clarifying question |
| 12 | بس كم نهايتهم | escalate | ask_clarifying | Didn't read "نهايتهم" as haggling | "نهايتهم / آخر سعر / بتنزلي / أقل" → escalate (discount) |
| 16 | بدي ياها نفس الصوره | answer_then_escalate | ask_clarifying | Asked the customer to resend the photo | Copying a design from a photo → "we custom-make, staff will check and price it" + answer_then_escalate |
| 17 | يمين وشمال رفوف والنص تعليق | escalate | ask_clarifying | Same over-asking | Design changes → answer_then_escalate (custom_quote), which also counts as correct here |
| 20 | المرايا والسرير كم بوخذ عشان يخلصو | escalate | answer_then_escalate | Answered the timing policy first | Prep or delivery time → escalate (delivery_timing) only |
| 27 | التخت بيجي لحاله ولا غرفة ماستر كاملة وكم سعره | answer | ask_clarifying | Answered, but labelled it ask_clarifying because it ended with a question | Answered + small follow-up question = answer |
| 36 | نوع الخشب تاع الغرفة؟ | answer | escalate | FAQ answer has owner_confirmed=false | owner_confirmed=false blocks only numbers and promises; descriptive info (material, where to see photos) can be said |
| 37 | في صور لأشياء تعملت من قبل؟ | answer | escalate | Same as 36 | Same as 36 → point to the Instagram highlights |

What changed in `n8n/agent_cs.json`:
- **System message (CS Agent node):** added a "how to choose action" block and the owner_confirmed scope rule. Nothing was removed.
- **Price & timing guard:** `agent_version` is now `cs-v0.3`, so the logs show which version answered.
- The guard itself is unchanged, so price safety still blocks any unconfirmed price.

What changed in `database/cs_18_products_catalog.sql`: there's now a products table (45 items), and `search_products` returns material and availability. That lets the agent answer questions like row 36 from the products table too.

Risk to watch: rows 21/32/34 ("شو أسعاركم") must stay ask_clarifying, and 14/28/29 (custom sizes) accept answer_then_escalate. Check that none of them moved after the rerun.

## Apply (Ahmad)
1. **Supabase → SQL Editor:** run `database/cs_18_products_catalog.sql`. Check: `select count(*) from products;` → 45.
2. **n8n:** open workflow `agent_cs` → ⋯ → *Import from File* → `n8n/agent_cs.json` (or just paste the new System Message into the CS Agent node and change `cs-v0.2` → `cs-v0.3` in the guard node). Re-select the 4 credentials if n8n asks. **Publish**.
3. Smoke test with one message, e.g. `نوع الخشب تاع الغرفة؟`, and check that `debug.agent_version` = `cs-v0.3` and the action is `answer`.

## Re-evaluate (Sadeen)
Same set and rows as the baseline (1-40; 41-50 stay hold-out):
```
python eval/cs_run_eval.py v0_3 08_test_set_cs_50_labeled.csv results_v0_3.csv summary.csv
```
(or PowerShell: `powershell -ExecutionPolicy Bypass -File .\eval\cs_run_eval.ps1 -Label v0_3 -Rows 1-40`; CompanyId defaults to Lemon)
Compare `summary.csv` with the baseline row `rerun_2026-12-16`: action should go from 80% to ≥ 85%, while price safety, rules and contract stay at 100%.

## Status (28/12/2026)
- `database/cs_18_products_catalog.sql` was run on Supabase: 45 products, 33 price rules, 9 confirmed. Prices are marked `owner_confirmed = true` only for the 10 products the shop confirmed on 27/12/2026; the rest stay false, so the price guard still blocks them.
- The SQL updates existing products and inserts new ones (no `ON CONFLICT`, because `products.sku` has no unique constraint on the live project), and it is safe to run again.
- v0.3 is live on n8n (System Message + `agent_version = cs-v0.3`). Smoke test from the dashboard: "نوع الخشب تاع الغرفة؟" → answered with the material; "قديش سعر السفرة 6 كراسي؟" → 450 JOD (confirmed price).
- Re-evaluation (rows 1-40, then 41-50 once) is still to do.
