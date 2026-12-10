#!/usr/bin/env python3
"""
MarketPilot AI — Router evaluation (Role 2)

Reads Role 1's labeled file AS-IS and sends every message to the n8n Router webhook.
Measures accuracy on two levels:
  1. sub_intent (19 detailed labels from Role 1)
  2. intent (5 routing classes, derived from the label via SUB_TO_INTENT)

Usage:
  python eval_router.py data/router_dev_30.csv           # tune the prompt on this
  python eval_router.py data/router_test_120.csv         # final number (don't tune on it)
  python eval_router.py data/router_dev_30.csv --limit 10
  python eval_router.py FILE --no-context                    # ablation: without the store's last message

Stdlib only.
"""
import argparse, csv, json, os, sys, time, uuid, urllib.request, urllib.error
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

# Keep in sync with n8n "Parse + map + rules" node and docs/router_internals.md §2
SUB_TO_INTENT = {'price_inquiry': 'customer_service', 'product_inquiry': 'customer_service', 'product_specification': 'customer_service', 'availability_inquiry': 'customer_service', 'delivery_inquiry': 'customer_service', 'store_information': 'customer_service', 'product_images_request': 'customer_service', 'cleaning_care_inquiry': 'customer_service', 'payment_inquiry': 'customer_service', 'media_share': 'customer_service', 'context_dependent': 'customer_service', 'complaint': 'escalate', 'customization_request': 'escalate', 'purchase_intent': 'escalate', 'invoice_request': 'escalate', 'order_inquiry': 'escalate', 'greeting': 'other', 'thanks_feedback': 'other', 'other': 'other', 'marketing_request': 'marketing', 'seo_request': 'seo'}
INTENTS = ["customer_service", "marketing", "seo", "escalate", "other"]

COLS = {  # first matching column name wins (substring, case-insensitive)
    "text":    ["نص الرسالة", "message_text", "message", "text"],
    "label":   ["التصنيف الصحيح", "label", "sub_intent", "intent", "التصنيف"],
    "type":    ["نوع الرسالة", "message_type", "type"],
    "context": ["آخر رسالة من المحل", "last_store_message", "context"],
    "id":      ["#", "id"],
}
TYPE_MAP = {"نص": "text", "صورة/مرفق": "image", "بوست/ريل مبعوت": "shared_post",
            "نص (رد على ستوري)": "story_reply_text", "رد/تفاعل على ستوري": "story_reaction"}


def find_col(keys, cands):
    for c in cands:
        for k in keys:
            if c.lower() == k.strip().lower():
                return k
    for c in cands:
        for k in keys:
            if c.lower() in k.strip().lower():
                return k
    return None


def call_router(url, payload, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode())
    data = data[0] if isinstance(data, list) else data
    data["_client_ms"] = int((time.time() - t0) * 1000)
    return data


def prf(y_true, y_pred, cls):
    tp = sum(t == cls and p == cls for t, p in zip(y_true, y_pred))
    fp = sum(t != cls and p == cls for t, p in zip(y_true, y_pred))
    fn = sum(t == cls and p != cls for t, p in zip(y_true, y_pred))
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0), tp + fn


def acc(a, b):
    return sum(x == y for x, y in zip(a, b)) / len(a) if a else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--url", default="http://localhost:5678/webhook/main-agent")
    ap.add_argument("--company-id", default="00000000-0000-4000-8000-000000000001")  # test company (UUID required by the Router)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--provider", choices=["anthropic", "groq"], default=os.environ.get("LLM_PROVIDER", "anthropic").lower(),
                    help="provider n8n is configured with (LLM_PROVIDER); only picks the default --sleep. The real one is read from n8n's reply")
    ap.add_argument("--sleep", type=float, default=None, help="seconds between requests (default: 2 for anthropic, 8 for groq free-tier limits)")
    ap.add_argument("--model", default="", help="override ROUTER_MODEL for this run (to compare models)")
    ap.add_argument("--no-context", action="store_true", help="don't send the store's last message")
    a = ap.parse_args()
    if a.sleep is None:
        a.sleep = 8.0 if a.provider == "groq" else 2.0

    rows = list(csv.DictReader(open(a.csv, encoding="utf-8-sig", newline="")))
    if not rows:
        sys.exit("CSV is empty")
    keys = rows[0].keys()
    col = {k: find_col(keys, v) for k, v in COLS.items()}
    if not col["text"] or not col["label"]:
        sys.exit(f"Missing text/label column. Found: {list(keys)}")
    unknown = sorted({r[col['label']].strip() for r in rows} - set(SUB_TO_INTENT) - set(INTENTS))
    if unknown:
        sys.exit(f"Labels not in SUB_TO_INTENT (add them): {unknown}")
    if a.limit:
        rows = rows[: a.limit]

    out, errors, tokens, lat = [], 0, 0, []
    seen_providers, seen_models = set(), set()
    for i, r in enumerate(rows, 1):
        gold_sub = r[col["label"]].strip()
        gold_int = SUB_TO_INTENT.get(gold_sub, gold_sub)
        text = r[col["text"]].strip()
        mtype = TYPE_MAP.get((r.get(col["type"]) or "").strip(), "text") if col["type"] else "text"
        ctx = "" if a.no_context or not col["context"] else (r.get(col["context"]) or "").strip()
        payload = {"request_id": str(uuid.uuid4()), "company_id": a.company_id, "channel": "test",
                   "message_type": mtype, "message_text": "" if text in ("—", "-") else text,
                   "context": {"last_store_message": ctx}, "timestamp": datetime.now().astimezone().isoformat()}
        if a.model:
            payload["model"] = a.model
        try:
            res = call_router(a.url, payload, a.timeout)
            rt = res.get("router", {})
            sub, intent, conf = rt.get("sub_intent", "ERROR"), rt.get("intent", "ERROR"), rt.get("confidence", "")
            final, source, reason, disc = res.get("final_intent", "ERROR"), rt.get("source", ""), rt.get("reason", ""), rt.get("discount_request", "")
            if res.get("provider"): seen_providers.add(res["provider"])
            if res.get("model"): seen_models.add(res["model"])
            tokens += (res.get("prompt_tokens") or 0) + (res.get("completion_tokens") or 0)
            lat.append(res.get("latency_ms") or res["_client_ms"])
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError, KeyError) as e:
            sub = intent = final = "ERROR"; conf = source = disc = ""; reason = str(e)[:200]; errors += 1
        ok = "✓" if sub == gold_sub else ("~" if intent == gold_int else "✗")
        print(f"[{i:>3}/{len(rows)}] {ok} {gold_sub:<22} → {sub:<22} conf={conf} {source:<4} {text[:40]}")
        out.append({"id": r.get(col["id"], i) if col["id"] else i, "message_type": mtype, "message_text": text,
                    "store_context": ctx, "gold_sub_intent": gold_sub, "router_sub_intent": sub,
                    "gold_intent": gold_int, "router_intent": intent, "final_intent": final,
                    "confidence": conf, "discount_request": disc, "source": source,
                    "sub_correct": int(sub == gold_sub), "intent_correct": int(intent == gold_int), "reason": reason})
        time.sleep(a.sleep)

    n = len(out)
    gs, ps = [o["gold_sub_intent"] for o in out], [o["router_sub_intent"] for o in out]
    gi, pi = [o["gold_intent"] for o in out], [o["router_intent"] for o in out]
    llm = [o for o in out if o["source"] == "llm"]
    rule = [o for o in out if o["source"] == "rule"]
    subs = sorted(set(gs), key=lambda s: -gs.count(s))
    present = [s for s in subs]
    macro_sub = sum(prf(gs, ps, s)[2] for s in present) / len(present)
    esc_p, esc_r, esc_f, esc_n = prf(gi, pi, "escalate")
    owner = sum(o["final_intent"] == "escalate" for o in out)

    provider = "/".join(sorted(seen_providers)) or a.provider
    if seen_providers and seen_providers != {a.provider}:
        print(f"WARNING: n8n answered with provider={provider}, but --provider={a.provider} (only affected --sleep)")
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    tag = Path(a.csv).stem + ("_noctx" if a.no_context else "") + "_" + provider.replace("/", "-")
    if a.model:
        tag += "_" + a.model.replace("/", "-")
    outdir = Path(__file__).parent
    res_csv = outdir / f"results_{tag}_{stamp}.csv"
    with open(res_csv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)

    md = [f"# Router evaluation — {Path(a.csv).name} — {datetime.now():%Y-%m-%d %H:%M}", "",
          f"Provider: **{provider}** · Model: {a.model or ('/'.join(sorted(seen_models)) or 'default (ROUTER_MODEL)')} · Context sent: {'no' if a.no_context else 'yes (last store message)'} · Messages: **{n}** · Errors: {errors}", "",
          "| Metric | Value |", "|---|---|",
          f"| **Sub-intent accuracy (19 labels)** | **{acc(gs, ps):.1%}** |",
          f"| Sub-intent macro F1 | {macro_sub:.3f} |",
          f"| **Intent accuracy (5 routes)** | **{acc(gi, pi):.1%}** |",
          f"| Escalation recall (didn't miss owner cases) | {esc_r:.1%} ({esc_n} cases) |",
          f"| Escalation precision | {esc_p:.1%} |",
          f"| Sent to owner after rules (discount / low confidence) | {owner}/{n} = {owner/n:.1%} |",
          f"| Text messages via LLM — sub-intent accuracy | {acc([o['gold_sub_intent'] for o in llm], [o['router_sub_intent'] for o in llm]):.1%} ({len(llm)}) |",
          f"| Non-text via rule — sub-intent accuracy | {acc([o['gold_sub_intent'] for o in rule], [o['router_sub_intent'] for o in rule]):.1%} ({len(rule)}) |",
          f"| Avg latency | {sum(lat)/len(lat):.0f} ms |" if lat else "| Avg latency | n/a |",
          f"| Total tokens | {tokens} |", "",
          "## Per sub-intent", "", "| Sub-intent | Route | Precision | Recall | F1 | Support |", "|---|---|---|---|---|---|"]
    for s in subs:
        p, r_, f_, k = prf(gs, ps, s)
        md.append(f"| {s} | {SUB_TO_INTENT.get(s, s)} | {p:.2f} | {r_:.2f} | {f_:.2f} | {k} |")
    cols = INTENTS + (["ERROR"] if errors else [])
    cm = defaultdict(Counter)
    for t, p in zip(gi, pi):
        cm[t][p] += 1
    md += ["", "## Intent confusion matrix (rows = human, cols = router)", "",
           "| human \\ router | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for t in INTENTS:
        if sum(cm[t].values()):
            md.append(f"| {t} | " + " | ".join(str(cm[t][p]) for p in cols) + " |")
    md += ["", "## Errors (✗ = wrong route, ~ = right route, wrong sub-intent)", "",
           "| # | | Human | Router | Conf | Message | Store context |", "|---|---|---|---|---|---|---|"]
    for o in out:
        if not o["sub_correct"]:
            mark = "~" if o["intent_correct"] else "✗"
            clean = lambda s: str(s)[:60].replace("|", "/").replace("\n", " ")
            md.append(f"| {o['id']} | {mark} | {o['gold_sub_intent']} | {o['router_sub_intent']} | {o['confidence']} | {clean(o['message_text'])} | {clean(o['store_context'])} |")
    rep = outdir / f"report_{tag}_{stamp}.md"
    rep.write_text("\n".join(md), encoding="utf-8")
    print("\n" + "\n".join(md[:15]) + f"\n\nSaved: {res_csv.name}, {rep.name}")


if __name__ == "__main__":
    main()
