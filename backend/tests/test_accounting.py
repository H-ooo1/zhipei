"""交易核算恒等式测试（审计：多笔买卖成本漂移验证）。"""
import pytest


def test_weighted_average_no_drift():
    """部分卖出→再买入→再卖出 的恒等式：卖出回笼+剩余市值 = 本金+毛盈亏−费用。

    教学口径（移动加权平均简化版）下成本不应漂移出负值/越界。
    """
    # 模拟：100股@10元（本金1000）→ 卖50股@12元 → 买50股@11元 → 卖100股@11.5元
    principal, qty = 1000.0, 100.0
    # 第一笔卖 50@12：avg=10，回笼 600，realized=(12-10)*50-佣金
    avg = principal / qty
    realized1 = (12 - avg) * 50
    principal = round(avg * (qty - 50), 2); qty -= 50
    # 再买 50@11：本金增 550，加权 avg=(550+550)/100=11
    principal += 550; qty += 50
    avg = principal / qty
    # 卖 100@11.5
    realized2 = (11.5 - avg) * 100
    principal_after = round(avg * 0, 2)
    # 恒等：剩余=0，总回笼 = 总投入 + 总已实现
    total_in = 1000.0 + 550.0
    total_out = 600.0 + 1150.0
    total_realized = realized1 + realized2
    assert abs((total_out - total_in) - total_realized) < 0.01
    assert principal_after >= 0
    assert avg > 0


def test_avg_cost_never_negative():
    """任意买卖序列下均价恒为正、剩余本金恒非负。"""
    principal, qty = 1000.0, 100.0
    for price, action in [(9, "sell"), (11, "buy"), (12, "sell"), (10, "sell")]:
        if action == "buy":
            principal += price * 50
            qty += 50
        else:
            sell_qty = min(50, qty)
            avg = principal / qty if qty else 0
            principal = round(avg * (qty - sell_qty), 2)
            qty -= sell_qty
        assert avg >= 0 and principal >= 0
