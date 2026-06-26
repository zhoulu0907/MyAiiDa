"""数据质量 / 可信度规则测试（TC-QLT-001/002/003/004）。"""

from __future__ import annotations

from app.models.enums import QualityStatus
from app.services.quality import default_confidence, evaluate_experiment_quality, has_abnormal


# TC-QLT-001 系统自动采集默认可信度 1.0
def test_confidence_system_auto_is_1():
    assert default_confidence("system") == 1.0


# TC-QLT-002 外部同步缺校验值 0.8
def test_confidence_external_missing_checksum_is_08():
    assert default_confidence("external", has_checksum=False) == 0.8


def test_confidence_external_with_checksum_is_1():
    assert default_confidence("external", has_checksum=True) == 1.0


# 人工补录 0.6
def test_confidence_manual_is_06():
    assert default_confidence("manual") == 0.6


# TC-QLT-003 缺参数/配置/状态窗口 → incomplete
def test_quality_incomplete_when_missing_parameter():
    s = evaluate_experiment_quality(
        parameter_set_id=None,
        config_snapshot_id="c1",
        state_window_id="s1",
        abnormal_flags={},
    )
    assert s == QualityStatus.INCOMPLETE


def test_quality_incomplete_when_missing_any_of_three():
    assert (
        evaluate_experiment_quality(
            parameter_set_id="p",
            config_snapshot_id=None,
            state_window_id="s",
            abnormal_flags={},
        )
        == QualityStatus.INCOMPLETE
    )


# TC-QLT-004 状态窗口异常 → warning
def test_quality_warning_when_abnormal():
    s = evaluate_experiment_quality(
        parameter_set_id="p",
        config_snapshot_id="c",
        state_window_id="s",
        abnormal_flags={"vibration": True},
    )
    assert s == QualityStatus.WARNING


def test_quality_unknown_when_complete_and_no_abnormal():
    s = evaluate_experiment_quality(
        parameter_set_id="p",
        config_snapshot_id="c",
        state_window_id="s",
        abnormal_flags={},
    )
    assert s == QualityStatus.UNKNOWN


def test_has_abnormal_detects_nonempty():
    assert has_abnormal({"vibration": True}) is True
    assert has_abnormal({}) is False
    assert has_abnormal(None) is False
