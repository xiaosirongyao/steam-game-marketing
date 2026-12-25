from __future__ import annotations

import json
import logging

import httpx

from app.config import settings

log = logging.getLogger(__name__)


def _heuristic(metrics: dict) -> dict:
    sources = [s for s in metrics.get("by_platform", []) if s.get("visits") or s.get("wishlists")]
    content = [c for c in metrics.get("content_attribution", []) if c.get("visits") or c.get("wishlists")]
    best_source = max(sources, key=lambda x: (x.get("wishlists", 0), x.get("wishlist_rate", 0)), default=None)
    best_content = max(content, key=lambda x: (x.get("wishlists", 0), x.get("visits", 0)), default=None)
    has_social = bool(metrics.get("totals", {}).get("social_available"))
    findings = []
    if best_source:
        findings.append(
            f"按可归因愿望单，{best_source['key']} 表现最好："
            f"{best_source.get('wishlists', 0)} 个愿望单，访问→愿望单 "
            f"{best_source.get('wishlist_rate', 0)}%。"
        )
    else:
        findings.append("Steam UTM 数据不足，暂不能判断最佳渠道。")
    if best_content:
        findings.append(
            f"内容 {best_content.get('utm_content') or best_content.get('key')} "
            f"贡献 {best_content.get('wishlists', 0)} 个愿望单；"
            f"访问 {best_content.get('visits', 0)} 次。"
        )
    if not has_social:
        findings.append("没有社交媒体曝光/点击数据，不能计算点击率或广告 CAC。")
    elif metrics["totals"].get("spend", 0) > 0:
        if metrics["totals"].get("purchases", 0) > 0:
            findings.append(
                f"可计算广告 CAC ≈ {metrics['totals']['cac']:.2f}（花费/购买）；"
                "这不是平台佣金或总收入口径。"
            )
        else:
            findings.append("有广告花费但无购买数据，暂不能计算 CAC。")
    else:
        findings.append("社交媒体数据没有花费字段；CAC 不适用，不代表免费获客。")

    tests = []
    if best_source:
        tests.append(f"用同一素材在 {best_source['key']} 做 A/B：只改变开头 2 秒钩子。")
    tests.append("把表现最好的内容重剪为 9:16 与 16:9，分别投放并保留独立 utm_content。")
    tests.append("连续 7 天保持相同活动 ID，只改变素材，避免把渠道变化和素材变化混在一起。")
    if has_social:
        tests.append("对曝光高但点击低的平台，先改封面/标题；对点击高但 Steam 访问低的平台，检查链接与落地页。")
    warnings = [
        "社交媒体点击不等于 Steam 有效访问；本报告不把两者相加。",
        "Steam 仅提供聚合 UTM 数据，本报告是近似归因，不是逐用户归因。",
        "不要把所有新增愿望单都归因给社交媒体。",
    ]
    return {
        "provider": "heuristic",
        "best_platform": best_source["key"] if best_source else None,
        "best_content": best_content.get("utm_content") if best_content else None,
        "findings": findings,
        "recommended_tests": tests,
        "warnings": warnings,
        "data_gaps": [] if has_social else ["social_impressions_clicks_spend"],
    }


def _prompt(metrics: dict) -> str:
    compact = {
        "period": metrics.get("period"),
        "totals": metrics.get("totals"),
        "by_platform": metrics.get("by_platform", [])[:8],
        "by_campaign": metrics.get("by_campaign", [])[:8],
        "content_attribution": metrics.get("content_attribution", [])[:8],
        "weekly_trend": metrics.get("weekly_trend", [])[-8:],
    }
    return (
        "You are a game marketing analyst. Use ONLY the provided aggregate metrics. "
        "Do not invent numbers or causal claims. Social clicks are not Steam visits; "
        "Steam attribution is approximate. Return strict JSON with keys: "
        "best_platform, best_content, findings (string[]), recommended_tests (string[]), "
        "warnings (string[]), data_gaps (string[]). Metrics:\n"
        + json.dumps(compact, ensure_ascii=False)
    )


def _ai(metrics: dict) -> dict:
    provider = (settings.ai_provider or "mock").lower()
    if provider == "ollama":
        url = settings.ollama_base_url.rstrip("/") + "/api/chat"
        payload = {
            "model": settings.ollama_model,
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.2, "num_predict": 900},
            "messages": [{"role": "user", "content": _prompt(metrics)}],
        }
        with httpx.Client(timeout=180) as client:
            resp = client.post(url, json=payload)
            resp.raise_for_status()
            content = (resp.json().get("message") or {}).get("content", "")
    elif provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY 未配置")
        with httpx.Client(timeout=120) as client:
            resp = client.post(
                settings.openai_base_url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={
                    "model": settings.openai_model,
                    "temperature": 0.2,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "user", "content": _prompt(metrics)}],
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
    else:
        raise RuntimeError("AI_PROVIDER=mock，没有可用的分析模型")
    start, end = content.find("{"), content.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("模型未返回 JSON")
    data = json.loads(content[start : end + 1])
    return {
        "provider": f"{provider}-{settings.ollama_model if provider == 'ollama' else settings.openai_model}",
        "best_platform": data.get("best_platform"),
        "best_content": data.get("best_content"),
        "findings": [str(x) for x in data.get("findings", [])][:10],
        "recommended_tests": [str(x) for x in data.get("recommended_tests", [])][:10],
        "warnings": [str(x) for x in data.get("warnings", [])][:10],
        "data_gaps": [str(x) for x in data.get("data_gaps", [])][:10],
    }


def generate_insights(metrics: dict, use_ai: bool = False) -> dict:
    heuristic = _heuristic(metrics)
    if not use_ai:
        return heuristic
    try:
        result = _ai(metrics)
        if not result["findings"]:
            raise ValueError("AI insights empty")
        result["warnings"] = list(dict.fromkeys(heuristic["warnings"] + result["warnings"]))
        result["fallback"] = False
        return result
    except Exception as exc:  # noqa: BLE001
        log.warning("AI 营销分析失败，回退规则分析: %s", type(exc).__name__)
        heuristic["ai_error"] = type(exc).__name__
        return heuristic
