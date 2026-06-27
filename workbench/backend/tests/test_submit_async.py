"""GAP-P0-003：真实异步 submit（daemon 化）。

dev 用 core.sqlite_dos profile 无 RabbitMQ broker，无法真实 submit（无 daemon 消费）；
此处验证：
- TC-P0-003-01：``is_async_capable()`` 在 dev profile 返回 False。
- TC-P0-003-02：参数扫描经同步降级（run_get_node）产生真实 ProcessNode，输入 links 记录
  各组合参数；提交后立即返回短编号（不等计算结束）。
- calcfunction 不可 submit → ``submit_async`` 抛 RuntimeError（优雅降级触发器，不调真实 submit）。
"""

from __future__ import annotations

import pytest
from aiida import orm

from app.daemon_runner import is_async_capable, submit_async, submit_run
from app.example_workflow import relax_structure


def _setup(lead_client, make_structure, register_dat, db_session):
    """建项目 + 一个结构资产，返回 (project_short_id, structure_dat)。"""
    proj = lead_client.post("/api/workbench/projects", json={"name": "P", "goal": ""}).json()
    structure = make_structure("Si-seed")
    sid = register_dat(db_session, structure)
    return proj["short_id"], sid


def test_is_async_capable_false_in_dev():
    """TC-P0-003-01：dev sqlite profile 无 broker → 不具备异步提交能力。"""
    assert is_async_capable() is False


def test_submit_async_rejects_calcfunction(make_structure):
    """calcfunction 不可 submit → submit_async 抛 RuntimeError（供调用方降级，不调真实 submit）。"""
    structure = make_structure("Si-x")
    with pytest.raises(RuntimeError):
        submit_async(relax_structure, structure=structure, parameters=orm.Dict({"scale": 1.0}))


def test_submit_run_sync_fallback_in_dev(make_structure):
    """dev 无 broker → submit_run 走同步降级：mode='sync'、节点 finished、有输出。"""
    structure = make_structure("Si-y")
    outputs, node, mode = submit_run("relax", {"structure": structure, "parameters": {"scale": 0.9}})
    assert mode == "sync"
    assert node.process_state.value == "finished"
    assert node.exit_status == 0
    assert outputs is not None  # 同步降级路径计算已完成，有输出


def test_param_scan_creates_real_nodes(lead_client, make_structure, register_dat, db_session):
    """TC-P0-003-02：3 组参数 → 3 个真实 ProcessNode，输入 links 记录各组合参数；
    提交后立即返回短编号（不等计算）。"""
    proj, sid = _setup(lead_client, make_structure, register_dat, db_session)
    resp = lead_client.post(
        "/api/workbench/experiments",
        json={
            "template_id": "relax",
            "project_short_id": proj,
            "data_inputs": {"structure": sid},
            "parameters": {"scale": [0.95, 1.0, 1.05]},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["count"] == 3
    assert body["batch_short_id"].startswith("EXP-")

    runs = body["runs"]
    assert len(runs) == 3
    # 提交后立即返回：每个 run 都有短编号 + pk + process_state（同步降级=finished）
    scales: set[float] = set()
    for run in runs:
        assert run["short_id"].startswith("RUN-")
        assert run["pk"]
        assert run["process_state"] == "finished"
        node = orm.load_node(run["pk"])
        # 输入 links 记录该组合的参数（parameters Dict）
        scales.add(round(node.inputs.parameters.get_dict()["scale"], 4))
    assert scales == {0.95, 1.0, 1.05}
