"""风险分类模型接口：预测与评估指标（需登录）。"""

from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import User, risk_label, Trade, AdaptationCheck
from app.services import risk_model

router = APIRouter(prefix="/api/model", tags=["风险模型"])


class PredictIn(BaseModel):
    answers: dict = Field(default_factory=dict, description="问卷作答 {'q1': 3, ...}")
    trade_count: int = Field(default=0, ge=0, description="近30天交易次数")
    over_risk_count: int = Field(default=0, ge=0, description="超风险尝试次数")


@router.post("/predict", summary="模型预测风险等级（问卷+行为特征）")
def predict(body: PredictIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # 行为特征后端自行统计（与 submit_assessment 同款口径）——不信任前端入参
    _tc = db.query(Trade).filter(Trade.user_id == user.id).count()
    _oc = (db.query(AdaptationCheck)
           .filter(AdaptationCheck.user_id == user.id, AdaptationCheck.decision != "allow")
           .count())
    level = risk_model.predict_level(body.answers, _tc, _oc)
    if level is None:
        return {"available": False, "message": "模型产物未就绪，请先运行 ml/train.py"}
    return {"available": True, "model_level": level, "risk_label": risk_label(level)}


@router.get("/metrics", summary="模型评估指标（准确率/混淆矩阵/错分方向）")
def metrics(user: User = Depends(get_current_user)):
    data = risk_model.load_metrics()
    if data is None:
        return {"available": False, "message": "模型产物未就绪，请先运行 ml/train.py"}
    return {"available": True, **data}
