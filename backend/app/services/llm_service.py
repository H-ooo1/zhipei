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

# glm-5.x 是思考型模型，实测 low 档全流程也要 15-25 秒；
# 现场演示若嫌慢可调回 8 秒（会频繁走降级模板），或后续改成后台生成+前端轮询
TIMEOUT_SECONDS = 30.0

# 提示词务必简短：glm-5.x 对冗长指令会产生失控的长思考链，
# 曾把 2048 输出预算全部耗在思考上导致正文为空
SYSTEM_PROMPT = (
    "你是投资者适当性管理助手。根据给定数据生成100-150字中文个性化适配说明："
    "引用测评或行为依据说明原因，附风险提示，不用承诺性表述。只输出正文。"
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
    _llm_sem()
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
        # glm-5.x 思考链会消耗大量输出预算：2048 仍被吃光，4096 留足正文空间
        "max_tokens": 4096,
        # glm-5.x 系列始终思考且不可关闭：low 档控制思考开销，
        # 思考内容走 delta.reasoning_content，不会被计入正文
        "thinking": {"type": "enabled", "effort": "low"},
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}

    try:
        text = ""
        n_data = 0
        finish_reason = None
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
                    n_data += 1
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    import json

                    chunk = json.loads(data)["choices"][0]
                    finish_reason = chunk.get("finish_reason") or finish_reason
                    text += chunk.get("delta", {}).get("content") or ""
        if text.strip():
            return text.strip(), "llm"
        logger.warning(
            "LLM 返回空正文(降级): data行数=%s finish_reason=%s 文本长度=%s",
            n_data, finish_reason, len(text),
        )
        return offline_template(ctx), "offline_template"
    except Exception as exc:  # 超时/断网/额度不足/格式变化 → 降级
        logger.warning("LLM 调用异常(降级): %s: %s", type(exc).__name__, exc)
        return offline_template(ctx), "offline_template"


# ==================== 问AI（投资教育问答） ====================

ASK_SYSTEM_PROMPT = (
    "你是投资者教育助手。用不超过200字中文回答：解释投资概念、风险与费用知识，"
    "结合用户风险等级给适当性提示；不推荐具体股票或基金，不承诺收益，"
    "结尾提醒市场有风险。只输出正文。"
)

ASK_OFFLINE = (
    "【AI 暂不可用，已自动降级】目前无法连接大模型服务。"
    "可以先浏览系统的「风险画像」和「费用揭示」板块了解基础知识："
    "风险与收益正相关，佣金与管理费会侵蚀收益，产品等级不应超出自身承受能力。"
    "市场有风险，投资须谨慎。"
)


_LLM_SEMAPHORE = None


def _llm_sem():
    """LLM 全局并发限制（最多 2 个同时生成，其余排队 30s 超时降级）。"""
    import threading

    global _LLM_SEMAPHORE
    if _LLM_SEMAPHORE is None:
        _LLM_SEMAPHORE = threading.Semaphore(2)
    return _LLM_SEMAPHORE


def ask_ai(question: str, user_level: int | None) -> tuple[str, str]:
    """投资教育问答。返回 (回答, 来源)：ai / offline。任何异常不抛出。"""
    settings = get_settings()
    if not settings.llm_api_key:
        return ASK_OFFLINE, "offline"

    level_ctx = f"（用户风险承受能力等级：C{user_level}）" if user_level else ""
    payload = {
        "model": settings.llm_model,
        "stream": True,
        "messages": [
            {"role": "system", "content": ASK_SYSTEM_PROMPT},
            {"role": "user", "content": f"{question}{level_ctx}"},
        ],
        "temperature": 0.7,
        "max_tokens": 4096,
        "thinking": {"type": "enabled", "effort": "low"},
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

                    text += json.loads(data)["choices"][0].get("delta", {}).get("content") or ""
        if text.strip():
            return text.strip(), "ai"
        return ASK_OFFLINE, "offline"
    except Exception as exc:
        logger.warning("问AI调用异常(降级): %s: %s", type(exc).__name__, exc)
        return ASK_OFFLINE, "offline"


MONTHLY_SYSTEM = (
    "你是投资者适当性管理系统的风控分析师。根据用户的本月交易与持仓数据，"
    "生成一段简明的月度投资行为分析（200字以内）。必须包含：交易频率评价、"
    "风险适配状态（超风险尝试要明确指出）、费用对收益的侵蚀提醒、以及一条改进建议。"
    "语气客观温和，不构成投资建议。"
)


def generate_monthly_report(ctx: dict) -> tuple[str, str]:
    """AI 持仓月报。返回 (报告, 来源)：ai / offline。任何异常不抛出。"""
    settings = get_settings()
    lines = [f"{k}：{v}" for k, v in ctx.items()]
    user_prompt = "本月数据如下：\n" + "\n".join(lines)
    if not settings.llm_api_key:
        return offline_template(ctx), "offline"
    payload = {
        "model": settings.llm_model,
        "stream": True,
        "messages": [
            {"role": "system", "content": MONTHLY_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.5,
        "max_tokens": 2048,
        "thinking": {"type": "enabled", "effort": "low"},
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

                    text += json.loads(data)["choices"][0].get("delta", {}).get("content") or ""
        return (text.strip() or offline_template(ctx), "ai") if text.strip() else (offline_template(ctx), "offline")
    except Exception:
        return offline_template(ctx), "offline"


DAILY_SYSTEM = (
    "你是财经市场日报编辑。基于给定的当日市场数据（指数收盘、领涨领跌板块、热门股表现），"
    "生成一段 150 字以内的市场日评：先概括当日市场基调，再点出最显著的结构性特征，"
    "结尾加一句面向普通投资者的风险提示。客观克制，不预测涨跌。"
)


def generate_daily_comment(ctx: dict) -> tuple[str, str]:
    """AI 日报点评。返回 (点评, 来源)。任何异常不抛出。"""
    settings = get_settings()
    lines = [f"{k}：{v}" for k, v in ctx.items()]
    user_prompt = "当日市场数据：\n" + "\n".join(lines)
    if not settings.llm_api_key:
        fallback = "今日市场数据已汇总（AI 点评服务暂不可用）。请以收盘数据为准理性看待单日波动，注意仓位与风险控制。"
        return fallback, "offline"
    payload = {
        "model": settings.llm_model,
        "stream": True,
        "messages": [
            {"role": "system", "content": DAILY_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.6,
        "max_tokens": 4096,
        "thinking": {"type": "enabled", "effort": "low"},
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

                    text += json.loads(data)["choices"][0].get("delta", {}).get("content") or ""
        if not text.strip():
            return "今日市场数据已汇总（AI 点评生成为空）。请理性看待单日波动，注意风险控制。", "offline"
        return text.strip(), "ai"
    except Exception:
        return "今日市场数据已汇总（AI 点评服务暂不可用）。请理性看待单日波动，注意风险控制。", "offline"
