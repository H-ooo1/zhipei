"""AI 个性化解释服务（OpenAI 兼容接口，默认智谱 GLM-4-Flash）。

设计原则：
- AI 只生成解释文案，不做任何拦截/放行决策（决策在 rule_engine）；
- 无 Key、超时、接口失败一律降级：返回离线模板文案，ai_source 标注来源，
  保证业务主流程永不因 AI 故障而中断（任务书要求的降级方案）。
"""

import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# 现场演示/评审环境下不能让用户干等：AI 超过 8 秒直接降级
TIMEOUT_SECONDS = 8.0

SYSTEM_PROMPT = (
    "你是证券公司的投资者适当性管理助手。根据给定的用户风险测评数据、交易行为和产品信息，"
    "用中文生成一段 100-150 字的个性化适配说明。要求："
    "1. 引用用户的具体测评或行为依据；2. 说明匹配或不适配的原因；"
    "3. 包含明确的风险提示；4. 语气专业克制，不夸大不劝诱；"
    "5. 不出现'稳赚不赔''保本'等承诺性表述。只输出说明正文。"
)


def build_user_prompt(ctx: dict) -> str:
    answers = ctx.get("answers") or {}
    answer_brief = "；".join(f"第{k}题选{v}" for k, v in sorted(answers.items())) or "无"
    return (
        f"用户风险等级：C{ctx['user_risk_level']}；"
        f"测评得分：{ctx.get('score', '未知')}（问卷作答：{answer_brief}）；"
        f"该用户近30天超风险尝试次数：{ctx.get('over_risk_attempts', 0)} 次；"
        f"产品：{ctx['product_name']}（{ctx['product_code']}，风险等级 R{ctx['product_risk_level']}）；"
        f"系统判定结果：{ctx['decision']}（命中规则 {ctx['rule_id']}）。"
        f"请生成个性化适配说明。"
    )


def offline_template(ctx: dict) -> str:
    """AI 不可用时的降级文案（离线模板，同样引用测评依据，可解释）。"""
    decision_text = {"allow": "符合适当性匹配要求", "warn": "超出您的承受能力一级，请谨慎确认",
                     "block": "超出您的承受能力两级及以上，已被拦截"}[ctx["decision"]]
    hint = {
        1: "建议从货币、国债类低波动产品开始了解",
        2: "建议以债券、稳健理财类产品为主",
        3: "可在股债均衡类产品中做配置",
        4: "可适度参与权益类产品，注意仓位控制",
        5: "请仍需关注单一产品集中度风险",
    }.get(ctx["user_risk_level"], "")
    return (
        f"【离线模板】您的风险承受能力为 C{ctx['user_risk_level']}"
        f"（测评得分 {ctx.get('score', '未知')}），目标产品 {ctx['product_name']} 为 R{ctx['product_risk_level']}，"
        f"{decision_text}。{hint}。市场有风险，投资须谨慎。"
    )


def generate_explanation(ctx: dict) -> tuple[str, str]:
    """返回 (说明文本, 来源)。来源: llm=大模型生成 / offline_template=降级模板。

    任何异常都不抛出——AI 是增强项，不能阻塞交易主流程。
    """
    settings = get_settings()
    if not settings.llm_api_key:
        return offline_template(ctx), "offline_template"

    payload = {
        "model": settings.llm_model,
        "stream": True,  # 该通道仅支持流式
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(ctx)},
        ],
        "temperature": 0.7,
        "max_tokens": 400,
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}

    try:
        text = ""
        with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
            with client.stream(
                "POST",
                f"{settings.llm_base_url.rstrip('/')}/chat/completions",
                json=payload,
                headers=headers,
            ) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    import json

                    delta = json.loads(data)["choices"][0].get("delta", {})
                    text += delta.get("content") or ""
        text = text.strip()
        if not text:
            return offline_template(ctx), "offline_template"
        return text, "llm"
    except Exception as exc:  # 超时/断网/额度不足/格式变化 → 降级
        logger.warning("LLM explanation failed, fallback to offline template: %s", exc)
        return offline_template(ctx), "offline_template"
