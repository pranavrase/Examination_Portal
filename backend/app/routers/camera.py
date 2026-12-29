from typing import Literal, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, get_current_active_user, require_role
from app.models.user import User
from app.services import camera_service

router = APIRouter(tags=["Camera Monitoring"])


class CameraCheckRequest(BaseModel):
    state: Literal["ok", "no_face", "multiple_faces", "camera_off"]
    photo: Optional[str] = Field(None, max_length=200_000, description="Base64 JPEG, without a data: prefix")
    warning: bool = Field(False, description="True when the face has been missing long enough to count")


@router.post(
    "/exam-attempts/{attempt_id}/camera",
    status_code=status.HTTP_200_OK,
    summary="Send the student's camera state and latest photo",
    dependencies=[Depends(require_role(["student"]))],
)
def post_camera_check(
    attempt_id: int,
    payload: CameraCheckRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    return camera_service.record_camera_check(
        db=db,
        attempt_id=attempt_id,
        current_user=current_user,
        state=payload.state,
        photo=payload.photo,
        warning=payload.warning,
    )
