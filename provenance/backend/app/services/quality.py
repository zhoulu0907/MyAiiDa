"""数据质量与可信度规则（PRD §9）。"""

from __future__ import annotations

from typing import Literal

from app.models.enums import QualityStatus

Source = Literal["system", "external", "manual"]


def default_confidence(source: Source, *, has_checksum: bool = True) -> float:
    """按来源返回默认可信度。

    - system 自动采集：1.0
    - external 外部同步：缺校验值 0.8，有校验值 1.0
    - manual 人工补录：0.6
    """
    if source == "system":
        return 1.0
    if source == "external":
        return 0.8 if not has_checksum else 1.0
    if source == "manual":
        return 0.6
    return 1.0


def has_abnormal(abnormal_flags: dict | None) -> bool:
    """状态窗口是否存在异常标记。"""
    return bool(abnormal_flags)


def evaluate_experiment_quality(
    *,
    parameter_set_id: str | None,
    config_snapshot_id: str | None,
    state_window_id: str | None,
    abnormal_flags: dict | None,
) -> QualityStatus:
    """评估实验质量状态：异常优先 warning，缺失关键上下文 incomplete。"""
    if has_abnormal(abnormal_flags):
        return QualityStatus.WARNING
    if not (parameter_set_id and config_snapshot_id and state_window_id):
        return QualityStatus.INCOMPLETE
    return QualityStatus.UNKNOWN
