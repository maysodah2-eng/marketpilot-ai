"""Focused tests for company-scoped caption generation and validation."""
from datetime import date

from marketpilot.agents.marketing_config import load_marketing_config, MarketingConfigNotFound
from marketpilot.tools.captions import write_caption_from_config


def make_item(config):
    on_date = date(2026, 12, 14)
    topic = config["topics"]["sample_coffee"]
    return {
        "topic_key": "sample_coffee", "topic": topic["angle"],
        "format": config["post_formats"][0], "date": on_date.isoformat(),
        "weekday": config["weekday_labels"][str(on_date.weekday())],
        "confirmed_prices": config["topic_prices"].get("sample_coffee", []),
        "needs_owner_check": topic["needs_owner_check"], "check_reason": topic["check_reason"],
    }


def run():
    config = load_marketing_config("synthetic_cafe_test", allow_test_profiles=True)
    item = make_item(config)
    safe = "Try our sample coffee drink today and enjoy a simple moment with every sip."
    result = write_caption_from_config(item, lambda system, prompt: safe, config)
    assert result["caption"] == safe and result["issues"] == []

    rejected = write_caption_from_config(item, lambda system, prompt: "Our best free sample coffee drink is here today.", config)
    assert rejected["caption"] is None and any("synthetic unsupported promotional claim" in x for x in rejected["issues"])

    wrong = dict(item, topic="LeMoN confirmed prices")
    mismatch = write_caption_from_config(wrong, lambda system, prompt: safe, config)
    assert mismatch["caption"] is None and "topic does not match selected company's configuration" in mismatch["issues"]

    missing_price = dict(item, confirmed_prices=[{"category": "x"}])
    price_mismatch = write_caption_from_config(missing_price, lambda system, prompt: safe, config)
    assert price_mismatch["caption"] is None and "price facts do not match selected company's configured topic prices" in price_mismatch["issues"]

    try:
        load_marketing_config("synthetic_cafe_test")
    except MarketingConfigNotFound:
        pass
    else:
        raise AssertionError("test-only config must be blocked in production mode")
    print("PASS: config-specific prompt and safe caption")
    print("PASS: config-specific banned-claim rejection")
    print("PASS: cross-company topic mismatch rejection")
    print("PASS: configured price tampering rejection")
    print("PASS: test-only config blocked in production mode")


if __name__ == "__main__":
    run()
