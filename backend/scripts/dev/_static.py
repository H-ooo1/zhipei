"""静态反射检查：所有 <模型>.<字段> 引用 vs 模型实际字段——抓 AttributeError 类 bug。"""
import re
import importlib

# 1) 收集模型类与其字段
from app.models import User, Product, Position, Trade, Order, WatchlistItem, PriceAlert, \
    RiskAssessment, AdaptationCheck, ReviewTask, AuditLog

models = {}
for cls in (User, Product, Position, Trade, Order, WatchlistItem, PriceAlert,
            RiskAssessment, AdaptationCheck, ReviewTask, AuditLog):
    models[cls.__name__] = set(cls.__table__.columns.keys())

print("模型字段清单:")
for name, cols in models.items():
    print(f"  {name}: {sorted(cols)}")

# 2) 扫描 api/ 下所有 <Model>.<field> 引用
issues = []
import glob
files = glob.glob("app/api/*.py") + glob.glob("app/services/*.py") + ["app/main.py"]
for f in files:
    src = open(f, encoding="utf-8").read()
    for m in re.finditer(r'\b(' + "|".join(models.keys()) + r')\.(\w+)', src):
        cls, field = m.group(1), m.group(2)
        if field not in models[cls] and field not in ("__table__", "__name__", "query", "id"):
            line_no = src[:m.start()].count("\n") + 1
            issues.append((f, line_no, cls, field, src[line_start:].split("\n")[0].strip() if (line_start := src.rfind("\n", 0, m.start()) + 1) else ""))

print()
if issues:
    print(f"发现 {len(issues)} 处字段引用错误:")
    for f, ln, cls, field, line in issues:
        print(f"  ✗ {f}:{ln}  {cls}.{field}  ← {line[:70]}")
else:
    print("✓ 无字段引用错误")
