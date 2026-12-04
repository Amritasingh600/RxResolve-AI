"""Chatbot assistant endpoint: POST /api/chat."""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

import chat_service
from auth import get_current_user
from database import get_db
from models import User
from routers.cases import get_case_or_404
from schemas import ChatRequest, ChatResponse

logger = logging.getLogger("rxresolveai.chat")

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not chat_service.rate_limiter.allow(user.id):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait a moment before sending another message.",
        )

    case = get_case_or_404(db, payload.case_id) if payload.case_id is not None else None
    history = [item.model_dump() for item in payload.history[-chat_service.MAX_HISTORY_MESSAGES :]]

    result = chat_service.generate_chat_reply(
        db=db,
        message=payload.message,
        case=case,
        history=history,
    )

    # Log only non-sensitive metadata; never log message text or API keys.
    logger.info("Chat handled for user_id=%s case_id=%s mode=%s", user.id, payload.case_id, result["mode"])
    return ChatResponse(**result)
