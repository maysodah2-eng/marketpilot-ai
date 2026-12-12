"""Local response adapters for the Marketing and SEO Agent Contract v1.2.

This deliberately does not change the shared draft contract used by other
project components. It adapts only responses returned by these two agents.
"""

from copy import deepcopy


def _status(value):
    return {
        "ok": "success",
        "success": "success",
        # The old agent state means owner/human intervention in the current
        # Marketing and SEO flows; it is not a request for more customer input.
        "needs_human": "escalated",
        "needs_info": "needs_info",
        "escalated": "escalated",
        "error": "error",
    }.get(value, "error")


def _reply(status, warnings=()):
    base = {
        "success": "تم إكمال الطلب.",
        "needs_info": "تحتاج هذه الخطوة إلى معلومات إضافية.",
        "escalated": "تتطلب هذه الخطوة مراجعة بشرية.",
        "error": "تعذر إكمال الطلب بسبب خطأ تقني.",
    }[status]
    notes = [warning.strip() for warning in warnings
             if isinstance(warning, str) and warning.strip()]
    return base if not notes else base + " ملاحظات: " + " ".join(notes)


def _marketing_posts(data):
    posts = []
    for item in data.get("items", []):
        if not isinstance(item, dict):
            continue
        # Main Agent consumes this collection as post suggestions. Do not put
        # owner-held, rejected, or not-yet-captioned plan items in that slot.
        caption = item.get("caption_draft")
        if (item.get("caption_status") != "drafted"
                or not isinstance(caption, str) or not caption.strip()
                or item.get("needs_owner_check") is True):
            continue
        post_date, post_time = item.get("date"), item.get("time")
        suggested_time = (
            f"{post_date} {post_time}" if post_date and post_time
            else post_time or post_date or ""
        )
        hashtags = item.get("hashtags_suggested", [])
        if not isinstance(hashtags, list):
            hashtags = []
        posts.append({
            "platform": item.get("platform") or "instagram",
            "caption": caption,
            "hashtags": hashtags,
            "suggested_time": suggested_time,
        })
    return posts


def _escalation_reason(agent, response, data):
    """Explain existing human-review states without escalating technical errors."""
    if agent == "marketing":
        items = data.get("items", [])
        if items and all(isinstance(item, dict) and item.get("caption_status") == "rejected"
                         for item in items):
            return "لم تنتج فحوص السلامة كابشنات صالحة؛ يرجى من مالك الشركة مراجعة العناصر والحقائق المعتمدة قبل المتابعة."
        return "تحتاج مخرجات التسويق إلى مراجعة مالك الشركة قبل اعتمادها أو استخدامها."

    task = response.get("task")
    if task == "compare_competitors" or data.get("comparison_status") == "needs_human":
        return "يلزم من مالك الشركة تأكيد صلة المنافسين ونطاق السوق قبل اعتماد المقارنة."
    if task == "website_seo":
        if data.get("owner_confirmation_required"):
            return "يرجى من مالك الشركة تأكيد رابط الموقع وملكيته قبل إجراء التدقيق."
        if data.get("audit_status") == "redirect_not_followed":
            return "يرجى من مالك الشركة مراجعة وجهة تحويل الموقع قبل متابعة التدقيق."
        return "تحتاج نتيجة تدقيق الموقع إلى مراجعة مالك الشركة قبل المتابعة."
    return "تحتاج نتيجة SEO إلى مراجعة مالك الشركة قبل اعتمادها أو اتخاذ إجراء بناءً عليها."


def adapt_agent_response(response, *, agent):
    """Convert a legacy agent result into the v1.2 envelope without data loss."""
    response = response if isinstance(response, dict) else {}
    status = _status(response.get("status"))
    legacy_error = response.get("error")

    if status == "error":
        error = deepcopy(legacy_error) if isinstance(legacy_error, dict) else {
            "code": "AGENT_ERROR",
            "message": "Agent returned an error without structured details.",
        }
        data = {"error": error}
    else:
        legacy_data = response.get("result")
        data = deepcopy(legacy_data) if isinstance(legacy_data, dict) else {}
        if agent == "marketing":
            data["posts"] = _marketing_posts(data)
        elif agent == "seo":
            # Preserve task-specific fields and expose the contract's stable
            # collection slots. Presence checklist items are platform-audit
            # evidence; other tasks may leave these collections empty.
            platforms = data.get("platforms")
            if not isinstance(platforms, list):
                checklist = data.get("checklist")
                platforms = deepcopy(checklist) if isinstance(checklist, list) else []
            keywords = data.get("keywords")
            descriptions = data.get("descriptions")
            data["platforms"] = platforms
            data["keywords"] = keywords if isinstance(keywords, list) else []
            data["descriptions"] = descriptions if isinstance(descriptions, list) else []

    sources = data.get("sources", []) if isinstance(data, dict) else []
    if not isinstance(sources, list):
        sources = []
    escalation_reason = (
        _escalation_reason(agent, response, data)
        if status == "escalated" and isinstance(data, dict) else None
    )
    result = {
        "request_id": response.get("request_id"),
        "agent": response.get("agent", agent),
        "status": status,
        "reply": _reply(status, response.get("warnings", [])),
        # The agents only flag owner/human work indicated by an existing
        # needs_human result; technical errors never request escalation.
        "escalate": status == "escalated",
        "escalation_reason": escalation_reason,
        # Neither agent currently calculates a calibrated confidence score.
        "confidence": None,
        "data": data,
        "sources": deepcopy(sources),
    }
    return result
