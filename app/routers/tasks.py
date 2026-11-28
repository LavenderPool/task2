import logging

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Task
from app.routers.helpers import flush_or_409, get_object_or_404
from app.schemas import TaskCreate, TaskRead, TaskStatus, TaskUpdate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskRead])
def list_tasks(
    project_id: int | None = Query(default=None),
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    logger.debug("Listing tasks project_id=%s status=%s", project_id, status_filter)
    query = db.query(Task)
    if project_id is not None:
        query = query.filter(Task.project_id == project_id)
    if status_filter is not None:
        query = query.filter(Task.status == status_filter)
    return query.order_by(Task.id).all()


@router.get("/{task_id}", response_model=TaskRead)
def get_task(task_id: int, db: Session = Depends(get_db)):
    return get_object_or_404(db, Task, task_id)


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)):
    task = Task(**payload.model_dump())
    db.add(task)
    flush_or_409(db, "task")
    db.commit()
    db.refresh(task)
    logger.info("Created task id=%s project_id=%s", task.id, task.project_id)
    return task


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(task_id: int, payload: TaskUpdate, db: Session = Depends(get_db)):
    task = get_object_or_404(db, Task, task_id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(task, field, value)
    flush_or_409(db, "task")
    db.commit()
    db.refresh(task)
    logger.info("Updated task id=%s fields=%s", task_id, sorted(changes))
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, db: Session = Depends(get_db)):
    task = get_object_or_404(db, Task, task_id)
    db.delete(task)
    flush_or_409(db, "task")
    db.commit()
    logger.info("Deleted task id=%s (comments cascade)", task_id)
