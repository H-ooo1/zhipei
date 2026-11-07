"""风险分类模型接口测试（TC-34 ~ TC-35）。"""

from tests.test_api import _register


def test_tc34_predict_returns_valid_level(client, user_token):
    """TC-34 正常：预测接口返回 1-5 级标签。"""
    _, headers = user_token
    resp = client.post("/api/model/predict", headers=headers,
                       json={"answers": {"0": 5, "1": 5, "2": 5, "3": 5, "4": 5},
                             "trade_count": 20, "over_risk_count": 2})
    assert resp.status_code == 200
    data = resp.json()
    if data.get("available"):
        assert 1 <= data["model_level"] <= 5
        assert data["risk_label"].startswith("R")
    else:
        # 模型产物未训练时允许降级，但不能报错
        assert "message" in data


def test_tc35_metrics_shape(client, user_token):
    """TC-35 正常：评估指标包含准确率、混淆矩阵与错分方向。"""
    _, headers = user_token
    resp = client.get("/api/model/metrics", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    if data.get("available"):
        assert 0 < data["accuracy"] <= 1
        assert len(data["confusion_matrix_1_to_5"]) == 5
        assert "dangerous（保守型被判激进，等级抬高）" in data["misclass_direction"]
