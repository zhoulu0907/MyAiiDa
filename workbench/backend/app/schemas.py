"""通用 Pydantic schema 与枚举。"""

from __future__ import annotations

from enum import Enum
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict


T = TypeVar("T")


# ---- 枚举（业务状态；对应 PRD §7）----


class Role(str, Enum):
    RESEARCHER = "researcher"
    LEAD = "lead"
    DATA_ADMIN = "data_admin"
    RESOURCE_ADMIN = "resource_admin"
    VISITOR = "visitor"


class RunStatus(str, Enum):
    """运行业务状态（上 §8.2）。"""

    DRAFT = "草稿"
    WAITING = "等待资源"
    RUNNING = "运行中"
    DONE = "已完成"
    NEEDS_ATTENTION = "需关注"
    STOPPED = "已停止"


class JudgementStatus(str, Enum):
    """研究判读状态（上 §5.3）。"""

    PENDING = "待判读"
    USABLE = "可用"
    DOUBTFUL = "存疑"
    EXCLUDED = "排除"


class QualityStatus(str, Enum):
    """数据质量状态（下 §13.2）。"""

    UNCHECKED = "未检查"
    AUTO_PASSED = "自动检查通过"
    NEEDS_CONFIRM = "待人工确认"
    USABLE = "可用"
    DOUBTFUL = "存疑"
    EXCLUDED = "排除"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


# ---- 通用响应 ----


class ObjectRef(BaseModel):
    """对象引用：图标 + 名称 + 类型 + 状态 + 短编号（禁止长 UUID 主列）。"""

    short_id: str | None = None
    name: str
    type: str
    status: str | None = None
    pk: int | None = None  # 仅详情/技术区使用


class Paginated(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None = None
    count: int = 0


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    role: Role


class ErrorResponse(BaseModel):
    code: str
    message: str
