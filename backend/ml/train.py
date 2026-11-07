"""风险等级分类模型：训练与评估脚本。

- 特征：问卷 5 题作答（1-5）+ 行为特征（近30天交易次数、超风险尝试次数）
- 标签：风险等级 C1-C5（1-5）
- 数据：模拟生成（课程演示用途，非真实调研数据，符合任务书合规要求）
- 产物：artifacts/model.pkl、artifacts/metrics.json、artifacts/dataset.csv

运行：conda activate fintech && python ml/train.py
"""

import json
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import cross_val_score, train_test_split

FEATURES = ["a1", "a2", "a3", "a4", "a5", "trade_count", "over_risk_count"]
LABEL = "risk_level"
ARTIFACT_DIR = Path(__file__).parent / "artifacts"
RANDOM_SEED = 42


def generate_dataset(n: int = 500) -> pd.DataFrame:
    """模拟生成带噪声的训练数据。

    生成逻辑（如实写进报告）：潜在风险偏好 = 问卷均值(权重0.75) + 行为特征(权重0.25)
    + 高斯噪声，离散化为 1-5 级。噪声水平约 ±0.8 级，保证任务非平凡。
    """
    rng = np.random.default_rng(RANDOM_SEED)

    # 问卷作答：用户固有偏好 pref 决定作答中心，作答有 ±1 抖动
    pref = rng.uniform(1, 5, n)
    answers = np.clip(np.rint(pref[:, None] + rng.normal(0, 0.7, (n, 5))), 1, 5)

    # 行为特征：与偏好相关，交易次数泊松分布，超风险尝试与偏好正相关且含噪声
    trade_count = rng.poisson(np.clip(pref * 2, 1, 30))
    over_rate = np.clip((pref - 3) / 4, 0, 0.6) + rng.normal(0, 0.05, n)
    over_risk_count = rng.binomial(np.maximum(trade_count, 1), np.clip(over_rate, 0, 0.8))

    # 潜在等级 + 噪声 → 离散标签
    behavior_score = np.log1p(trade_count) / np.log1p(30) * 2 + over_risk_count / 5
    latent = pref * 0.75 + behavior_score * 0.25 + rng.normal(0, 0.4, n)
    labels = np.clip(np.rint(latent), 1, 5).astype(int)

    df = pd.DataFrame(answers, columns=["a1", "a2", "a3", "a4", "a5"])
    df["trade_count"] = trade_count
    df["over_risk_count"] = over_risk_count
    df[LABEL] = labels
    return df


def train():
    ARTIFACT_DIR.mkdir(exist_ok=True)
    df = generate_dataset(500)
    df.to_csv(ARTIFACT_DIR / "dataset.csv", index=False)

    X, y = df[FEATURES], df[LABEL]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=RANDOM_SEED, stratify=y
    )

    model = RandomForestClassifier(n_estimators=200, random_state=RANDOM_SEED)
    model.fit(X_train, y_train)

    y_pred = model.predict(X_test)
    accuracy = accuracy_score(y_test, y_pred)
    f1_macro = f1_score(y_test, y_pred, average="macro")
    cv = cross_val_score(RandomForestClassifier(n_estimators=200, random_state=RANDOM_SEED),
                         X, y, cv=5)

    cm = confusion_matrix(y_test, y_pred, labels=[1, 2, 3, 4, 5])
    # 错分方向分析：真实等级 < 预测等级 = 把保守型判得更激进（危险方向，可能放行超风险交易）
    dangerous, conservative = 0, 0
    for true_l, pred_l in zip(y_test, y_pred):
        if pred_l > true_l:
            dangerous += 1
        elif pred_l < true_l:
            conservative += 1

    metrics = {
        "model": "RandomForestClassifier(n_estimators=200)",
        "features": FEATURES,
        "samples": int(len(df)),
        "train_samples": int(len(X_train)),
        "test_samples": int(len(X_test)),
        "accuracy": round(float(accuracy), 4),
        "f1_macro": round(float(f1_macro), 4),
        "cv_accuracy_mean": round(float(cv.mean()), 4),
        "cv_accuracy_std": round(float(cv.std()), 4),
        "confusion_matrix_1_to_5": cm.tolist(),
        "misclass_direction": {
            "dangerous（保守型被判激进，等级抬高）": int(dangerous),
            "conservative（激进型被判保守，等级压低）": int(conservative),
            "note": "危险方向错分会导致超风险交易被放行，是需要重点压低的一侧",
        },
        "data_source": "模拟生成数据（课程演示，非真实调研数据）",
        "trained_at": datetime.now().isoformat(timespec="seconds"),
    }
    (ARTIFACT_DIR / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    joblib.dump(model, ARTIFACT_DIR / "model.pkl")

    print(f"样本 {len(df)} 条 | 准确率 {accuracy:.2%} | F1(macro) {f1_macro:.3f} | 5折CV {cv.mean():.2%}±{cv.std():.3f}")
    print(f"错分方向：危险方向 {dangerous} 条 / 保守方向 {conservative} 条 / 测试集 {len(y_test)} 条")
    print(f"产物已写入 {ARTIFACT_DIR}")


if __name__ == "__main__":
    train()
