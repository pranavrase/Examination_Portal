from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.dependencies import get_db, require_role, get_current_active_user
from app.core.security import hash_password
from app.models.user import User
from app.models.role import Role
from app.schemas.user import UserResponse
from app.services import camera_service, user_service


router = APIRouter(
    prefix="/admin",
    tags=["Admin Management"],
    dependencies=[Depends(require_role("admin"))]
)


class ExaminerCreateRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, description="Password for examiner account")
    full_name: str = Field(..., min_length=2, description="Full name of examiner")


@router.post(
    "/examiners",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Examiner account (Admin only)"
)
def create_examiner(
    examiner_in: ExaminerCreateRequest,
    db: Session = Depends(get_db)
):
    """
    Creates a new examiner account.
    - Restricted to Admin role only.
    - Validates uniqueness of email.
    - Hashes password using bcrypt.
    - Assigns examiner role.
    """
    normalized_email = examiner_in.email.lower().strip()

    existing_user = db.query(User).filter(User.email == normalized_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email address is already registered"
        )

    examiner_role = db.query(Role).filter(Role.name == "examiner").first()
    if not examiner_role:
        examiner_role = Role(name="examiner")
        db.add(examiner_role)
        db.commit()
        db.refresh(examiner_role)

    user = User(
        email=normalized_email,
        full_name=examiner_in.full_name.strip(),
        password_hash=hash_password(examiner_in.password),
        role="examiner",
        is_active=True,
        is_verified=True,
    )
    user.roles.append(examiner_role)

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_200_OK,
    summary="Permanently delete a student or examiner account (Admin only)"
)
def delete_user(
    user_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    return user_service.delete_user(db=db, user_id=user_id, current_user=current_user)


class PhotoFilter(BaseModel):
    student_id: Optional[int] = None
    exam_id: Optional[int] = None
    from_date: Optional[datetime] = Field(None, description="Photos taken at or after this time")
    to_date: Optional[datetime] = Field(None, description="Photos taken before this time")


class PhotoDeleteRequest(PhotoFilter):
    ids: Optional[list[int]] = Field(None, max_length=500, description="Only these photos")


@router.get("/camera-photos", summary="Saved exam photos (Admin only)")
def list_camera_photos(
    filters: PhotoFilter = Depends(),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
    db: Session = Depends(get_db)
):
    return camera_service.list_photos(db=db, page=page, page_size=page_size, **filters.model_dump())


@router.post("/camera-photos/delete", summary="Delete saved exam photos (Admin only)")
def delete_camera_photos(
    payload: PhotoDeleteRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    return {"deleted": camera_service.delete_photos(db=db, current_user=current_user, **payload.model_dump())}
