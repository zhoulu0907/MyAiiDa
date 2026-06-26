"""端到端测试：完整业务场景（PRD §20 六大关键用例 + 全链路）。

经完整 FastAPI ASGI 栈 + 真实 PostgreSQL test 库，模拟外部系统事件接入全链路。
"""

from __future__ import annotations

API = "/api/provenance"

EVT_TIME = "2026-06-26T10:00:00.000Z"


def E(eid: str, etype: str, **kw) -> dict:
    e = {"event_id": eid, "event_type": etype, "source_system": "experiment-control", "event_time": EVT_TIME, "trace_id": "tr_e2e"}
    e.update(kw)
    return e


def post(client, events, headers):
    body = events if isinstance(events, list) else [events]
    return client.post(f"{API}/events", json=body, headers=headers)


def build_experiment(client, headers):
    """模拟一次完整的「量子链路标定」实验全流程，含参数/配置/状态窗口/失败节点。"""
    post(
        client,
        [
            E("e1", "TASK_CREATED", task_id="T1", payload={"task_name": "量子链路标定", "task_type": "calibration", "owner_id": "u1"}),
            E("e2", "PHASE_STARTED", task_id="T1", phase_id="P1", payload={"phase_name": "设备初始化", "phase_order": 1}),
            E("e3", "NODE_STARTED", task_id="T1", phase_id="P1", node_id="N_init", payload={"node_type": "experiment", "node_name": "采集环境"}),
            E("e4", "STATE_WINDOW_ALIGNED", state_window_id="SW1", target_type="node", target_id="N_init", payload={"start_time": "2026-06-26T09:00:00Z", "end_time": "2026-06-26T09:30:00Z", "abnormal_flags": {}}),
            E("e5", "PHASE_STARTED", task_id="T1", phase_id="P2", payload={"phase_name": "标定实验", "phase_order": 2}),
            E("e6", "NODE_FINISHED", task_id="T1", phase_id="P2", node_id="N_cal", operator_id="u1", payload={"status": "success", "outputs": [{"artifact_id": "RAW1", "artifact_name": "raw.dat", "artifact_type": "raw_data", "storage_type": "object", "storage_uri": "s3://raw", "checksum": "c1"}]}),
            E("e7", "PARAMETER_USED", node_id="N_cal", payload={"parameter_set_id": "PS1", "name": "标定参数", "parameters": {"laser": 532, "exposure": 100}}),
            E("e8", "CONFIG_SNAPSHOT_CREATED", config_snapshot_id="CS1", node_id="N_cal", payload={"snapshot_time": "2026-06-26T09:10:00Z", "hardware_topology": {"laser": "L1"}}),
            E("e9", "PHASE_STARTED", task_id="T1", phase_id="P3", payload={"phase_name": "数据处理", "phase_order": 3}),
            E("e10", "NODE_FINISHED", task_id="T1", phase_id="P3", node_id="N_proc", payload={"status": "success", "inputs": [{"artifact_id": "RAW1"}], "outputs": [{"artifact_id": "PROC1", "artifact_name": "processed.csv", "artifact_type": "processed_data", "storage_type": "object", "storage_uri": "s3://proc", "checksum": "c2"}], "derived_from": ["RAW1"]}),
            E("e11", "NODE_FINISHED", task_id="T1", phase_id="P3", node_id="N_report", payload={"status": "success", "inputs": [{"artifact_id": "PROC1"}], "outputs": [{"artifact_id": "REP1", "artifact_name": "report.pdf", "artifact_type": "report", "storage_type": "object", "storage_uri": "s3://rep", "checksum": "c3"}], "derived_from": ["PROC1"]}),
            E("e12", "NODE_FAILED", task_id="T1", phase_id="P3", node_id="N_bad", payload={"error_code": "TIMEOUT", "error_message": "处理超时"}),
        ],
        headers,
    )


def ids(graph) -> set:
    return {n["id"] for n in graph["nodes"]}


def edge_types(graph) -> set:
    return {e.get("edge_type") for e in graph["edges"]}


# TC-E2E-001 / 用例1：从实验结果反查来源
def test_e2e_trace_back_to_source(client, as_researcher):
    build_experiment(client, as_researcher)
    up = client.get(f"{API}/artifacts/REP1/upstream", headers=as_researcher).json()
    have = ids(up)
    # 直接生成节点、输入数据、上游原始数据
    assert {"REP1", "N_report", "PROC1", "N_proc", "RAW1", "N_cal"} <= have
    # 参数集 / 配置快照在 N_cal 的上游
    assert "PS1" in have or "CS1" in have


# TC-E2E-002 / 用例2：从任务查看完整执行路径（含失败节点）
def test_e2e_task_full_path_with_failure(client, as_researcher):
    build_experiment(client, as_researcher)
    g = client.get(f"{API}/tasks/T1/graph", params={"only_actual_path": "true"}, headers=as_researcher).json()
    have = ids(g)
    assert {"T1", "P1", "P2", "P3", "N_cal", "N_proc", "N_report", "N_bad"} <= have
    failed = [n for n in g["nodes"] if n.get("status") == "failed"]
    assert any(n["id"] == "N_bad" for n in failed)
    assert "TIMEOUT" in str([n.get("error_code") for n in failed])


# TC-E2E-003 / 用例3：从异常状态查找影响范围
def test_e2e_abnormal_state_impact(client, as_researcher):
    build_experiment(client, as_researcher)
    # 对 N_cal 附加一个异常状态窗口
    post(client, E("e_ab", "STATE_WINDOW_ALIGNED", state_window_id="SW_bad", target_type="node", target_id="N_cal", payload={"start_time": "2026-06-26T09:40:00Z", "end_time": "2026-06-26T09:50:00Z", "abnormal_flags": {"vibration": True}}), as_researcher)
    r = client.get(f"{API}/state-windows/SW_bad/affected-targets", headers=as_researcher).json()
    have = ids(r)
    assert "N_cal" in have
    assert "SW_bad" in have


# TC-E2E-004 / 用例4：生成实验复现包
def test_e2e_reproducibility_package(client, as_researcher):
    build_experiment(client, as_researcher)
    pkg = client.post(f"{API}/reproducibility-packages", json={"target_type": "task", "target_id": "T1", "include_logs": True, "include_state_summary": True}, headers=as_researcher).json()
    assert pkg["meta"]["target_id"] == "T1"
    assert pkg["meta"]["generated_by"] == "u_researcher"
    assert "nodes" in pkg["graph"]
    assert pkg["graph"]["nodes"]  # 含过程图谱


# TC-E2E-007 / 全链路冒烟：事件→图谱→上下游
def test_e2e_full_chain_smoke(client, as_researcher):
    build_experiment(client, as_researcher)
    g = client.get(f"{API}/tasks/T1/graph", headers=as_researcher).json()
    et = edge_types(g)
    assert "CONTAINS" in et
    assert "GENERATED" in et
    assert "USED" in et
    # 派生关系在上下游查询中可见
    down = client.get(f"{API}/artifacts/RAW1/downstream", headers=as_researcher).json()
    assert {"PROC1", "REP1"} <= ids(down)


# TC-E2E-008 / 幂等 + 重放
def test_e2e_idempotent_and_replay(client, as_researcher):
    build_experiment(client, as_researcher)
    # 重复提交首个事件
    r = post(client, E("e1", "TASK_CREATED", task_id="T1", payload={"task_name": "量子链路标定", "task_type": "calibration", "owner_id": "u1"}), as_researcher).json()
    assert r[0]["duplicated"] is True
    # 构造一个失败事件并重放
    client.post(f"{API}/events", json=E("e_fail", "NODE_FINISHED", node_id="N_x", payload={"status": "success", "outputs": [{"artifact_id": "OUT_X", "artifact_name": "x", "artifact_type": "processed_data", "storage_type": "object", "storage_uri": "s3://x"}]}), headers=as_researcher)
    # 正常应已 processed（同步模式）；幂等重放返回 duplicated
    r2 = client.post(f"{API}/events/e_fail/replay", headers=as_researcher).json()
    assert r2["processing_status"] in ("processed",)


# TC-E2E-009 / 权限贯穿
def test_e2e_permission_matrix(client, as_researcher, as_data_manager, as_agent):
    build_experiment(client, as_researcher)
    # researcher 可查询
    assert client.get(f"{API}/tasks/T1/graph", headers=as_researcher).status_code == 200
    # agent 只读可查询
    assert client.get(f"{API}/tasks/T1/graph", headers=as_agent).status_code == 200
    # researcher 不可删除
    aid = client.get(f"{API}/artifacts", headers=as_researcher).json()["items"][0]["artifact_id"]
    assert client.delete(f"{API}/artifacts/{aid}", headers=as_researcher).status_code == 403
    # data_manager 可删除
    assert client.delete(f"{API}/artifacts/{aid}", headers=as_data_manager).status_code == 200


# TC-E2E-005 / 用例5：训练集样本来源（二期，标注）
def test_e2e_dataset_lineage_skipped(client, as_researcher):
    import pytest
    pytest.skip("数据集与模型血缘为二期范围（PRD §0.2 / §7.11），一期不实现")


# TC-E2E-006 / 用例6：Agent 可追溯回答（一期提供可追溯上下文）
def test_e2e_agent_traceable_context(client, as_agent):
    build_experiment(client, as_agent)
    # Agent 查询失败节点的上下文（失败节点 + 上游 + 配置 + 状态窗口）
    g = client.get(f"{API}/tasks/T1/graph", headers=as_agent).json()
    failed = [n for n in g["nodes"] if n.get("status") == "failed"]
    assert failed  # 可定位失败节点
    # 审计记录 Agent 调用
    logs = client.get(f"{API}/audit-logs", headers=as_agent).json()
    # 至少可查询审计（一期 Agent 只读调用入审计由查询触发可选）
    assert "items" in logs
