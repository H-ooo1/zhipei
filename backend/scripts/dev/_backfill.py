"""只对缺失的 251 只 A股/ETF 补落库（限速+熔断+多源降级复用）。"""
import json, threading, time
from datetime import datetime
from app.core.database import SessionLocal
from app.services import quant

items = json.load(open("data/_missing_kline.json", encoding="utf-8"))
state = {"done": 0, "ok": 0, "fail": [], "total": len(items), "stop": False}

def worker():
    db = SessionLocal()
    for it in items:
        if state["stop"]:
            break
        code, ptype = it["code"], it["ptype"]
        try:
            k = quant.get_kline(code, ptype, "daily")
            if k.get("bars") and "sim" not in k.get("data_source", ""):
                state["ok"] += 1
            else:
                state["fail"].append(code)
        except Exception:
            state["fail"].append(code)
        state["done"] += 1
        if state["done"] % 30 == 0:
            print(f"进度 {state['done']}/{state['total']} ok={state['ok']} fail={len(state['fail'])}", flush=True)
    db.close()
    state["finished"] = datetime.now().isoformat()[11:19]
    print(f"完成: {state['done']}/{state['total']} ok={state['ok']} fail={len(state['fail'])} @ {state.get('finished')}", flush=True)
    json.dump(state, open("data/_backfill_state.json", "w", encoding="utf-8"), ensure_ascii=False)

t = threading.Thread(target=worker, daemon=True)
t.start()

# 主线程等待（最多 20 分钟）
t.join(timeout=1200)
print("最终:", json.dumps({k: (v if k != "fail" else len(v)) for k, v in state.items() if k != "stop"}, ensure_ascii=False))
if state["fail"]:
    print("失败清单:", state["fail"][:30])
