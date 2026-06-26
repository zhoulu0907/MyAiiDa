"""API 集成测试（TC-MDL / TC-EVT / TC-QRY / TC-REP / TC-PAR / TC-AUT 经 HTTP）。"""

from __future__ import annotations

API = "/api/provenance"


def evt(eid, etype, **kw):
    e = {
        "event_id": eid,
        "event_type": etype,
        "source_system": "test",
        "event_time": "2026-06-26T10:00:00Z",
        "trace_id": "t1",
    }
    e.update(kw)
    return e


def post_events(client, events, headers=None):
    body = events if isinstance(events, list) else [events]
    return client.post(f"{API}/events", json=body, headers=headers)


def build_chain(client, headers=None):
    post_events(client, evt("a_t", "TASK_CREATED", task_id="t", payload={"task_name": "T", "task_type": "calibration", "owner_id": "u"}), headers)
    post_events(client, evt("a_p", "PHASE_STARTED", task_id="t", phase_id="ph", payload={"phase_name": "P", "phase_order": 1}), headers)
    post_events(client, evt("a_raw", "ARTIFACT_REGISTERED", artifact_id="r", payload={"artifact_name": "raw", "artifact_type": "raw_data", "storage_type": "object", "storage_uri": "s3://r", "owner_id": "u"}), headers)
    post_events(client, evt("a_n1", "NODE_FINISHED", task_id="t", phase_id="ph", node_id="n1", payload={"status": "success", "inputs": [{"artifact_id": "r", "artifact_type": "raw_data"}], "outputs": [{"artifact_id": "mid", "artifact_name": "m", "artifact_type": "processed_data", "storage_type": "object", "storage_uri": "s3://m"}], "derived_from": ["r"]}), headers)
    post_events(client, evt("a_n2", "NODE_FINISHED", task_id="t", phase_id="ph", node_id="n2", payload={"status": "success", "inputs": [{"artifact_id": "mid", "artifact_type": "processed_data"}], "outputs": [{"artifact_id": "fin", "artifact_name": "f", "artifact_type": "report", "storage_type": "object", "storage_uri": "s3://f"}], "derived_from": ["mid"]}), headers)


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


# TC-EVT-001 / 002 经 API
def test_post_event_creates_and_idempotent(client, as_researcher):
    ev = evt("api_e1", "NODE_FINISHED", node_id="n", payload={"status": "success", "outputs": [{"artifact_id": "o", "artifact_name": "o", "artifact_type": "processed_data", "storage_type": "object", "storage_uri": "s3://o"}]})
    r1 = post_events(client, ev, as_researcher)
    assert r1.status_code == 200
    body = r1.json()
    assert body[0]["processing_status"] == "processed"
    assert body[0]["duplicated"] is False
    r2 = post_events(client, ev, as_researcher)
    assert r2.json()[0]["duplicated"] is True


# TC-MDL-001 注册产物建 GENERATED 边
def test_register_artifact_creates_generated(client, as_researcher):
    # 先建节点
    post_events(client, evt("m_n", "NODE_STARTED", node_id="mn", payload={"node_type": "compute", "node_name": "N"}), as_researcher)
    r = client.post(f"{API}/artifacts", json={"artifact_name": "x", "artifact_type": "processed_data", "storage_uri": "s3://x", "created_by_node_id": "mn"}, headers=as_researcher)
    assert r.status_code == 200
    art = r.json()
    up = client.get(f"{API}/artifacts/{art['artifact_id']}/upstream", headers=as_researcher).json()
    ids = {n["id"] for n in up["nodes"]}
    assert "mn" in ids


# TC-MDL-002 缺必填字段 422
def test_register_artifact_missing_field_422(client, as_researcher):
    r = client.post(f"{API}/artifacts", json={"artifact_name": "x", "artifact_type": "raw_data"}, headers=as_researcher)
    assert r.status_code == 422


# TC-MDL-003 列表筛选
def test_list_artifacts_filter(client, as_researcher):
    client.post(f"{API}/artifacts", json={"artifact_name": "a1", "artifact_type": "raw_data", "storage_uri": "s3://a1"}, headers=as_researcher)
    client.post(f"{API}/artifacts", json={"artifact_name": "a2", "artifact_type": "report", "storage_uri": "s3://a2"}, headers=as_researcher)
    r = client.get(f"{API}/artifacts", params={"artifact_type": "raw_data"}, headers=as_researcher)
    body = r.json()
    assert body["total"] >= 1
    assert all(a["artifact_type"] == "raw_data" for a in body["items"])


# TC-MDL-008 / TC-AUT-001 researcher 不可删除
def test_delete_artifact_forbidden_researcher(client, as_researcher):
    client.post(f"{API}/artifacts", json={"artifact_name": "d", "artifact_type": "raw_data", "storage_uri": "s3://d"}, headers=as_researcher)
    aid = client.get(f"{API}/artifacts", headers=as_researcher).json()["items"][0]["artifact_id"]
    r = client.delete(f"{API}/artifacts/{aid}", headers=as_researcher)
    assert r.status_code == 403


# TC-MDL-007 data_manager 可软删
def test_delete_artifact_soft_data_manager(client, as_data_manager):
    client.post(f"{API}/artifacts", json={"artifact_name": "d", "artifact_type": "raw_data", "storage_uri": "s3://d"}, headers=as_data_manager)
    aid = client.get(f"{API}/artifacts", headers=as_data_manager).json()["items"][0]["artifact_id"]
    r = client.delete(f"{API}/artifacts/{aid}", headers=as_data_manager)
    assert r.status_code == 200
    assert r.json()["physical"] is False
    # 列表不再含已删
    body = client.get(f"{API}/artifacts", headers=as_data_manager).json()
    assert all(a["artifact_id"] != aid for a in body["items"])


# TC-QRY-001 / 003 经 API
def test_task_graph_and_upstream_api(client, as_researcher):
    build_chain(client, as_researcher)
    g = client.get(f"{API}/tasks/t/graph", headers=as_researcher).json()
    ids = {n["id"] for n in g["nodes"]}
    assert {"t", "ph", "n1", "n2", "r", "mid", "fin"} <= ids
    up = client.get(f"{API}/artifacts/fin/upstream", headers=as_researcher).json()
    assert {"fin", "n2", "mid", "n1", "r"} <= {n["id"] for n in up["nodes"]}


# TC-REP-001 复现包
def test_reproducibility_api(client, as_researcher):
    build_chain(client, as_researcher)
    r = client.post(f"{API}/reproducibility-packages", json={"target_type": "task", "target_id": "t", "include_state_summary": True}, headers=as_researcher)
    assert r.status_code == 200
    pkg = r.json()
    assert pkg["meta"]["target_id"] == "t"
    assert "nodes" in pkg["graph"]
    assert pkg.get("note")  # 大文件引用提示


# TC-PAR-001 参数集去重
def test_parameter_set_dedup_api(client, as_researcher):
    body = {"parameter_set_id": "ps_a", "name": "P", "parameters": {"a": 1, "b": 2}, "created_by": "u"}
    r1 = client.post(f"{API}/parameter-sets", json=body, headers=as_researcher)
    # 不同 id，相同内容
    body2 = dict(body, parameter_set_id="ps_b")
    r2 = client.post(f"{API}/parameter-sets", json=body2, headers=as_researcher)
    assert r1.json()["hash"] == r2.json()["hash"]
    assert r1.json()["parameter_set_id"] == "ps_a"  # 返回首个


# TC-PAR-003 参数对比
def test_parameter_compare_api(client, as_researcher):
    client.post(f"{API}/parameter-sets", json={"parameter_set_id": "c1", "name": "P", "parameters": {"a": 1}}, headers=as_researcher)
    client.post(f"{API}/parameter-sets", json={"parameter_set_id": "c2", "name": "P", "parameters": {"a": 2, "b": 3}}, headers=as_researcher)
    r = client.get(f"{API}/parameter-sets/compare", params={"left": "c1", "right": "c2"}, headers=as_researcher)
    diff = r.json()
    assert "b" in diff["added"]
    assert diff["changed"]["a"] == {"left": 1, "right": 2}


# TC-AUT-005 审计日志
def test_audit_logs_api(client, as_data_manager):
    # 触发一次删除产生审计
    client.post(f"{API}/artifacts", json={"artifact_name": "d", "artifact_type": "raw_data", "storage_uri": "s3://d"}, headers=as_data_manager)
    aid = client.get(f"{API}/artifacts", headers=as_data_manager).json()["items"][0]["artifact_id"]
    client.delete(f"{API}/artifacts/{aid}", headers=as_data_manager)
    r = client.get(f"{API}/audit-logs", params={"action": "delete_or_archive"}, headers=as_data_manager)
    body = r.json()
    assert body["total"] >= 1
    assert body["items"][0]["action"] == "delete_or_archive"


# TC-AUT-007 agent 只读查询
def test_agent_readonly(client, as_agent):
    build_chain(client, as_agent)
    r = client.get(f"{API}/tasks/t/graph", headers=as_agent)
    assert r.status_code == 200
