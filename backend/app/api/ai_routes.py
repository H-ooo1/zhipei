"""问AI接口：投资教育问答（需登录，提问留痕审计）。"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import AuditLog, RiskAssessment, User
from app.services import llm_service

router = APIRouter(prefix="/api/ai", tags=["AI问答"])


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=200)


@router.post("/ask", summary="问AI（投资教育问答，回答结合用户风险等级）")
def ask(body: AskIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    latest = (
        db.query(RiskAssessment)
        .filter(RiskAssessment.user_id == user.id)
        .order_by(RiskAssessment.assessed_at.desc())
        .first()
    )
    level = latest.risk_level if latest else None
    answer, source = llm_service.ask_ai(body.question.strip(), level)

    db.add(AuditLog(user_id=user.id, action="ai_ask",
                    detail={"question": body.question[:200], "source": source}))
    db.commit()

    return {
        "answer": answer,
        "source": source,  # ai = 大模型生成 / offline = 降级文案
        "user_level": level,
    }
