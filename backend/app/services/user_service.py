from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import or_, select
from fastapi import HTTPException, status

from app.models.user import User
from app.models.role import Role
from app.models.activity import LoginSession
from app.models.attempt import AttemptAnswer, CodingSubmission, ExamAttempt, ExecutionResult
from app.models.camera import CameraAlert, CameraSession
from app.models.exam import Exam, ExamAssignment
from app.models.log import ActivityLog, TabSwitchLog
from app.models.notification import Notification
from app.models.question import Question
from app.models.result import Ranking, Result
from app.models.security import SecurityEvent
from app.schemas.user import UserListResponse, UserResponse


def list_users(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    email: Optional[str] = None,
    full_name: Optional[str] = None,
    role: Optional[str] = None,
    is_active: Optional[bool] = None
) -> UserListResponse:
    """
    Retrieves a paginated list of users with optional filtering parameters.
    """
    if page < 1:
        page = 1
    if page_size < 1:
        page_size = 20
    if page_size > 100:
        page_size = 100

    query = db.query(User)

    if email:
        query = query.filter(User.email.ilike(f"%{email.strip()}%"))

    if full_name:
        query = query.filter(User.full_name.ilike(f"%{full_name.strip()}%"))

    if role:
        target_role = role.lower().strip()
        query = query.filter(
            User.roles.any(Role.name == target_role)
        )

    if is_active is not None:
        query = query.filter(User.is_active == is_active)

    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()

    items_response = [UserResponse.model_validate(u) for u in items]

    return UserListResponse(
        items=items_response,
        page=page,
        page_size=page_size,
        total=total
    )


def get_user_by_id(db: Session, user_id: int) -> User:
    """Retrieves single user details by ID."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with ID {user_id} not found"
        )
    return user


def update_user_role(db: Session, user_id: int, role_name: str) -> User:
    """Assigns or updates a user's primary role."""
    user = get_user_by_id(db, user_id)
    normalized_role = role_name.lower().strip()

    role_obj = db.query(Role).filter(Role.name == normalized_role).first()
    if not role_obj:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid or non-existent role '{normalized_role}'"
        )

    # Set as primary role
    user.roles = [role_obj]

    db.commit()
    db.refresh(user)
    return user


def deactivate_user(db: Session, user_id: int) -> User:
    """
    Deactivates a user account (is_active = False).
    Does not delete the user record permanently.
    Prevents deactivating the final active admin account.
    """
    user = get_user_by_id(db, user_id)

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User account is already inactive"
        )

    # Prevent deactivating the last active admin
    is_admin = any(r.name == "admin" for r in user.roles)
    if is_admin:
        active_admins = (
            db.query(User)
            .filter(User.is_active == True)
            .filter(User.roles.any(Role.name == "admin"))
            .count()
        )
        if active_admins <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate the final active administrator account"
            )

    user.is_active = False

    # Deactivate active sessions
    active_sessions = db.query(LoginSession).filter(
        LoginSession.user_id == user.id,
        LoginSession.is_active == True
    ).all()
    for session in active_sessions:
        session.is_active = False

    db.commit()
    db.refresh(user)
    return user


def delete_user(db: Session, user_id: int, current_user: User) -> dict:
    """
    Permanently deletes a student or examiner with their own records: exam attempts, answers,
    results, photos, notifications and activity. Exams and questions they created are kept
    and move to the admin who deletes the account.
    """
    user = get_user_by_id(db, user_id)
    if user.id == current_user.id or any(r.name == "admin" for r in user.roles):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrator accounts cannot be deleted"
        )

    email, role = user.email, user.role

    def remove(model, condition):
        db.query(model).filter(condition).delete(synchronize_session=False)

    ranked_exams = [exam_id for (exam_id,) in db.query(Ranking.exam_id).filter(Ranking.student_id == user_id)]
    for model in (Exam, Question):
        db.query(model).filter(model.created_by == user_id).update(
            {"created_by": current_user.id}, synchronize_session=False
        )

    attempts = select(ExamAttempt.id).where(ExamAttempt.student_id == user_id)
    submissions = select(CodingSubmission.id).where(CodingSubmission.attempt_id.in_(attempts))
    remove(ExecutionResult, ExecutionResult.submission_id.in_(submissions))
    for model in (CodingSubmission, AttemptAnswer, Result, TabSwitchLog, CameraAlert, CameraSession):
        remove(model, model.attempt_id.in_(attempts))
    for model in (ExamAttempt, ExamAssignment, Ranking):
        remove(model, model.student_id == user_id)
    for model in (Notification, ActivityLog, LoginSession):
        remove(model, model.user_id == user_id)
    db.query(SecurityEvent).filter(SecurityEvent.user_id == user_id).update(
        {"user_id": None}, synchronize_session=False
    )
    db.expire(user)
    db.delete(user)
    db.commit()

    # Close the gap this student leaves in the leaderboards
    from app.services.activity_log_service import log_activity
    from app.services.ranking_service import compute_rankings_for_exam
    for exam_id in ranked_exams:
        compute_rankings_for_exam(exam_id, db)
    log_activity(
        db=db, action="system", user_id=current_user.id, entity_type="user", entity_id=user_id,
        description=f"Deleted {role} account {email}",
    )
    return {"message": f"Account '{email}' deleted"}
