# -*- coding: utf-8 -*-
"""
AI 场景例句与助记生成器
- 自动识别 Google Gemini (generativelanguage.googleapis.com) 并走极速原生接口
- 同时兼容 DeepSeek / OpenAI / 硅基流动等 OpenAI 兼容接口
零外部依赖，使用标准库 urllib.request，并配合本地 SQLite 缓存。
"""

import json
import urllib.error
import urllib.request
from typing import Dict


def _call_gemini_native(model: str, api_key: str, prompt: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.7},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    last_err = None
    for _ in range(2):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip()
        except urllib.error.HTTPError:
            raise
        except Exception as e:
            last_err = e
    raise last_err


def _call_openai_compat(base: str, model: str, api_key: str, prompt: str) -> str:
    url = f"{base.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "输出极简、实用、适合桌面通知弹窗阅读，不要废话，不要用 Markdown 星号。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
        "max_tokens": 220,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"].strip()


def generate_ai_example(word: str, meaning_cn: str, cfg: Dict[str, str]) -> str:
    api_key = (cfg.get("ai_api_key") or "").strip()
    if not api_key:
        return (
            "未配置 AI API Key。\n"
            "在主界面点击「✨ AI 例句设置」填入 Google Gemini 或 DeepSeek API Key，"
            "即可按你的【雅思6.5 / 美股 / 职场】场景一键生成地道短例句！"
        )

    base = (cfg.get("ai_api_base") or "https://generativelanguage.googleapis.com/v1beta/openai").strip()
    model = (cfg.get("ai_model") or "gemini-3.5-flash-lite").strip()
    scene = (cfg.get("ai_scene") or "雅思6.5 + 美股/职场日常").strip()

    prompt = (
        f"你是接地气的英文口语私教。请针对英文「{word}」（释义：{meaning_cn}），"
        f"结合「{scene}」场景，用纯文本（不要用**加粗**）精炼输出 3 行：\n"
        "例句：<1句地道简短英文，不超过12个词，方便跟读>\n"
        "翻译：<对应中文>\n"
        "提示：<1句极简口语用法或替换词块，15字以内>"
    )

    try:
        if "generativelanguage.googleapis.com" in base:
            return _call_gemini_native(model, api_key, prompt)
        return _call_openai_compat(base, model, api_key, prompt)
    except urllib.error.HTTPError as e:
        return f"AI 接口请求失败 (HTTP {e.code})，请检查 API Key 或模型名称。"
    except Exception as e:
        return f"AI 请求超时或网络异常：{e}"
