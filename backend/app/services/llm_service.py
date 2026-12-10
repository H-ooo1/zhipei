"""AI 个性化解释服务（OpenAI 兼容接口，默认智谱 GLM-4-Flash）。

设计原则：
- AI 只生成解释文案，不做任何拦截/放行决策（决策在 rule_engine）；
- 无 Key、超时、接口失败一律降级：返回离线模板文案，ai_source 标注来源，
  保证业务主流程永不因 AI 故障而中断（任务书要求的降级方案）。
"""

from contextlib import contextmanager
import json
import threading
import time

import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# glm-5.x 是思考型模型，实测 low 档全流程也要 15-25 秒；
# 现场演示若嫌慢可调回 8 秒（会频繁走降级模板），或后续改成后台生成+前端轮询
# thinking 模型首token慢(10-20s思考)，read必须给足；连接/写入单独收紧
LLM_TIMEOUT = httpx.Timeout(connect=5.0, read=60.0, write=10.0, pool=5.0)  # 免费模型(4.7-flash)高峰响应慢，read放宽到60s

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
    # 月报/日报 ctx 无 decision/user_risk_level 键（那是适配判定快照的）——用 get 兜底
    decision_text = {"allow": "符合适当性匹配要求", "warn": "超出您的承受能力一级，请谨慎确认",
                     "block": "超出您的承受能力两级及以上，已被拦截"}.get(ctx.get("decision"), "")
    _lvl = ctx.get("user_risk_level")
    hint = {
        1: "建议从货币、国债类低波动产品开始了解",
        2: "建议以债券、稳健理财类产品为主",
        3: "可在股债均衡类产品中做配置",
        4: "可适度参与权益类产品，注意仓位控制",
        5: "请仍需关注单一产品集中度风险",
    }.get(_lvl, "")
    return (
        f"【离线模板】{('您的风险承受能力为 C%d' % ctx['user_risk_level']) if ctx.get('user_risk_level') else '本次报告基于您的账户数据生成'}"
        f"（测评得分 {ctx.get('score', '未知')}），目标产品 {ctx['product_name']} 为 R{ctx['product_risk_level']}，"
        f"{decision_text}。{hint}。市场有风险，投资须谨慎。"
    )


# ==================== LLM 并发限流 ====================

_LLM_SEMAPHORE = None


def _limit_llm(offline_fn):
    """LLM 并发限流装饰器：信号量真正 acquire/release；排队超 30s 降级离线。

    offline_fn(*args, **kwargs) 返回 (离线文案, 离线来源)。
    """
    from functools import wraps

    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            global _LLM_SEMAPHORE
            if _LLM_SEMAPHORE is None:
                _LLM_SEMAPHORE = threading.Semaphore(4)  # 2预热+2用户并发
            sem = _LLM_SEMAPHORE
            if not sem.acquire(timeout=30):
                logger.warning("LLM 并发排队超30s，降级离线")
                return offline_fn(*args, **kwargs)
            try:
                return fn(*args, **kwargs)
            finally:
                sem.release()
        return wrapper
    return deco


@_limit_llm(lambda q, ul: (ASK_OFFLINE, "offline"))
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
        "thinking": {"type": "disabled"},  # 教学解释无需深度思考——提速+防免费模型超时（模型不支持时API自动忽略）
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}

    try:
        text = ""
        with httpx.Client(timeout=LLM_TIMEOUT) as client:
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
        "max_tokens": 3000,  # thinking模型思考本身占2000+字符，必须给正文留足配额
        "thinking": {"type": "disabled"},  # 教学解释无需深度思考——提速+防免费模型超时（模型不支持时API自动忽略）
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    try:
        text = ""
        with httpx.Client(timeout=LLM_TIMEOUT) as client:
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
        "thinking": {"type": "disabled"},  # 教学解释无需深度思考——提速+防免费模型超时（模型不支持时API自动忽略）
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    try:
        text = ""
        with httpx.Client(timeout=LLM_TIMEOUT) as client:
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
                    text += json.loads(data)["choices"][0].get("delta", {}).get("content") or ""
        if not text.strip():
            return "今日市场数据已汇总（AI 点评生成为空）。请理性看待单日波动，注意风险控制。", "offline"
        return text.strip(), "ai"
    except Exception:
        return "今日市场数据已汇总（AI 点评服务暂不可用）。请理性看待单日波动，注意风险控制。", "offline"



@_limit_llm(lambda ctx: (offline_template(ctx), "offline_template"))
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
        # glm-5.x 思考链会消耗大量输出预算：2048 仍被吃光，4096 留足正文空间
        "max_tokens": 4096,
        # glm-5.x 系列始终思考且不可关闭：low 档控制思考开销，
        # 思考内容走 delta.reasoning_content，不会被计入正文
        "thinking": {"type": "disabled"},  # 教学解释无需深度思考——提速+防免费模型超时（模型不支持时API自动忽略）
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}

    try:
        text = ""
        n_data = 0
        finish_reason = None
        with httpx.Client(timeout=LLM_TIMEOUT) as client:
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


# ==================== AI 辅助网络（卖出复盘/持仓诊断/自选分析/K线解读） ====================

ASSIST_SYSTEM_PROMPT = (
    "你是投资教育助手。基于给定数据生成150字以内的中文分析，"
    "语言平实、引用数据说话、给一条可执行建议，不预测股价，不承诺收益。只输出正文。"
)


@_limit_llm(lambda up, ot: (ot, "offline"))
def generate_text(user_prompt: str, offline_text: str) -> tuple[str, str]:
    """AI 辅助通用调用（信号量限并发；无Key/超时/失败 → 离线文案）。返回 (文案, 来源)。"""
    settings = get_settings()
    if not settings.llm_api_key:
        return offline_text, "offline"
    payload = {
        "model": settings.llm_model,
        "stream": True,
        "messages": [
            {"role": "system", "content": ASSIST_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.6,
        "max_tokens": 3000,  # thinking模型思考本身占2000+字符，必须给正文留足配额
        "thinking": {"type": "disabled"},  # 教学解释无需深度思考——提速+防免费模型超时（模型不支持时API自动忽略）
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    try:
        text = ""
        _t0 = time.time()
        with httpx.Client(timeout=LLM_TIMEOUT) as client:
            with client.stream("POST", settings.llm_base_url + "/chat/completions",
                               json=payload, headers=headers) as resp:
                for line in resp.iter_lines():
                    if time.time() - _t0 > 90:  # 流式总时长硬限（免费模型高峰慢，放宽；并发保护靠信号量）
                        logger.warning("AI流式总时长超90s，中断取已收集文本")
                        break
                    if not line or not line.startswith("data:"):
                        continue
                    chunk = line[5:].strip()
                    if chunk == "[DONE]":
                        break
                    try:
                        delta = json.loads(chunk)["choices"][0]["delta"]
                        text += delta.get("content") or ""
                    except Exception:
                        continue
        text = text.strip()
        if text and len(text) >= 50:
            return text, "ai"
        logger.warning("AI输出过短(%d字)，降级离线（用户可点重试）", len(text))
    except Exception as exc:
        logger.warning("AI生成失败，降级离线（用户可点重试）: %s", exc)
    return offline_text, "offline"


def sell_review_text(ctx: dict) -> tuple[str, str]:
    """卖出决策复盘。"""
    offline = (
        f"【离线模板】本次卖出 {ctx['name']}：持有 {ctx['hold_days']} 天，"
        f"收益率 {ctx['return_pct']}%（同期沪深300 {ctx['bench_pct']}%）。"
        f"卖出价位于持有期价格区间的 {ctx['price_percentile']} 分位。"
        + ("备注：" + ctx.get("note", "") + "。" if ctx.get("note") else "")
        + "复盘要点：卖出决策应基于逻辑（估值/目标价/仓位调整），而非情绪。市场有风险，投资须谨慎。"
    )
    prompt = (
        f"复盘一笔卖出：标的 {ctx['name']}（{ctx['code']}）；持有 {ctx['hold_days']} 天；"
        f"买入价 {ctx['buy_price']}，卖出价 {ctx['sell_price']}，收益率 {ctx['return_pct']}%；"
        f"同期沪深300 {ctx['bench_pct']}%；卖出价位于持有期价格区间 {ctx['price_percentile']} 分位；"
        f"期间最高 {ctx['period_high']} 最低 {ctx['period_low']}；"
        + (f"用户卖出备注：{ctx['note']}。" if ctx.get("note") else "")
        + "请复盘这次卖出决策。"
    )
    return generate_text(prompt, offline)


def portfolio_diagnosis_text(ctx: dict) -> tuple[str, str]:
    """持仓体检。"""
    offline = (
        f"【离线模板】当前持仓 {ctx['count']} 笔，总市值 ¥{ctx['market_value']}，"
        f"现金占比 {ctx['cash_pct']}%；最大单一持仓占比 {ctx['max_weight']}%"
        f"（{'集中度偏高，建议分散' if ctx['max_weight'] > 40 else '集中度合理'}）；"
        f"风险适配异常 {ctx['unfit']} 笔；累计收益 {ctx['total_pnl']}。"
        f"建议：关注仓位与风险匹配。市场有风险，投资须谨慎。"
    )
    prompt = (
        f"诊断投资组合：持仓 {ctx['count']} 笔；总市值 ¥{ctx['market_value']}；"
        f"现金 ¥{ctx['cash']}（占比 {ctx['cash_pct']}%）；最大单一持仓 {ctx['max_top']} 占比 {ctx['max_weight']}%；"
        f"风险适配异常 {ctx['unfit']} 笔；累计盈亏 ¥{ctx['total_pnl']}；"
        f"胜率 {ctx['win_rate']}%（{ctx['closed']} 笔已平仓）。请给出体检结论与一条建议。"
    )
    return generate_text(prompt, offline)


def watchlist_analysis_text(ctx: dict) -> tuple[str, str]:
    """自选组合分析。"""
    items_brief = "；".join(ctx["items_brief"][:8]) or "无"
    offline = (
        f"【离线模板】自选 {ctx['count']} 只：{items_brief}。"
        f"自选 {ctx['count']} 只，平均现价 {ctx['avg_price']} 元（行情快照口径，非涨跌幅）。"
        f"建议关注自选池的风险等级分布，避免全部集中在高波动品种。市场有风险，投资须谨慎。"
    )
    prompt = (
        f"分析自选组合（{ctx['count']} 只）：{items_brief}。平均现价 {ctx['avg_price']} 元（行情快照口径，非涨跌幅）。"
        f"请点评该自选池的结构特点与一条管理建议。"
    )
    return generate_text(prompt, offline)


def kline_reading_text(ctx: dict) -> tuple[str, str]:
    """K线走势解读。"""
    vol_r = ctx.get("volume_ratio")
    vol_line = f"今日量比 {vol_r}（较5日均量），量能趋势：{ctx.get('vol_trend')}" if vol_r else f"今日量能较30日均值 {ctx['vol_vs']}"
    fund = ctx.get("fund") or {}
    fund_line = (f"最近财报({fund.get('year')}Q{fund.get('quarter')})：ROE {fund.get('roe')}，每股收益 {fund.get('eps')}"
                 if fund.get("available") else "财报数据暂不可用")
    news_line = f"近期新闻标题：{ctx.get('news_titles')}"
    offline = (
        f"【离线模板】{ctx['name']} 近30个交易日：区间 {ctx['range_low']}~{ctx['range_high']}，"
        f"当前价 {ctx['last']} 位于区间 {ctx['pos_pct']} 分位，30日累计 {ctx['cum_chg']}%。{vol_line}。{fund_line}。"
        f"以上仅为历史数据描述，不构成投资建议。市场有风险，投资须谨慎。"
    )
    prompt = (
        f"从技术面、量能、基本面、消息面四个维度简评 {ctx['name']}（{ctx['code']}）近期状态：\n"
        f"1)技术面：近30日区间 {ctx['range_low']}~{ctx['range_high']}，当前 {ctx['last']}（区间 {ctx['pos_pct']} 分位），30日累计 {ctx['cum_chg']}%；\n"
        f"2)量能：{vol_line}；\n"
        f"3)基本面：{fund_line}；\n"
        f"4)消息面：{news_line}\n"
        f"各维度1-2句客观描述（利好/利空/中性），最后一句风险提示。不要预测股价，不要给买卖建议。"
    )
    return generate_text(prompt, offline)
