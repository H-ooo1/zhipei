"""风险等级模型推理服务：加载 ml/artifacts/model.pkl 做在线预测。

模型不可用时（产物缺失）返回 None，调用方降级为纯问卷等级——
与 AI 解释同一原则：模型是增强项，不阻塞主流程。
"""

import json
from functools import lru_cache
from pathlib import Path

ARTIFACT_DIR = Path(__file__).parent.parent.parent / "ml" / "artifacts"
FEATURES = ["a1", "a2", "a3", "a4", "a5", "trade_count", "over_risk_count"]


@lru_cache(maxsize=1)
def _load_model():
    import joblib

    path = ARTIFACT_DIR / "model.pkl"
    if not path.exists():
        return None
    try:
        return joblib.load(path)
    except Exception as exc:
        # 反序列化失败（sklearn 版本不匹配 / 产物损坏）：降级为纯问卷等级，不阻塞主流程
        import logging
        logging.getLogger("risk_model").warning(
            "模型产物加载失败(%s: %s)——降级纯问卷等级。"
            "模型产物仅由本地 ml/train.py 生成，勿加载外部 pickle；"
            "如 sklearn 版本变更请重训：python ml/train.py", type(exc).__name__, exc)
        return None


def _features(answers: dict, trade_count: int, over_risk_count: int) -> list[float]:
    def num(*keys):
        for k in keys:
            if k in answers:
                try:
                    return float(answers[k])
                except (TypeError, ValueError):
                    continue
        return 3.0  # 缺答取中间值

    # 问卷 10 题（键 "0".."9"），模型特征取前 5 题（训练口径 a1-a5）
    vals = [
        num("0"), num("1"), num("2"),
        num("3"), num("4"),
    ]
    return vals + [float(max(trade_count, 0)), float(max(over_risk_count, 0))]


def predict_level(answers: dict, trade_count: int = 0, over_risk_count: int = 0) -> int | None:
    """返回模型预测等级 1-5；模型不可用返回 None。"""
    model = _load_model()
    if model is None:
        return None
    import pandas as pd

    features = _features(answers, trade_count, over_risk_count)
    frame = pd.DataFrame([features], columns=FEATURES)
    return int(model.predict(frame)[0])


def load_metrics() -> dict | None:
    path = ARTIFACT_DIR / "metrics.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
