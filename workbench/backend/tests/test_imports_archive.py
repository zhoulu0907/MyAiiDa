"""TC archive 导入：plan + execute（archive 导出的对称能力，STEP2 §11.2）。"""

from __future__ import annotations

import tempfile
from pathlib import Path


def _make_archive(make_structure) -> bytes:
    """造一个 .aiida 归档（含一个 StructureData 节点）。"""
    from aiida.tools.archive.create import create_archive

    node = make_structure("seed-A")
    out_dir = Path(tempfile.mkdtemp(prefix="workbench-imp-arc-"))
    out_file = out_dir / "seed.aiida"
    create_archive([node], filename=str(out_file), test_run=False)
    return out_file.read_bytes()


def test_archive_import_plan(lead_client, make_structure):
    archive_bytes = _make_archive(make_structure)
    resp = lead_client.post(
        "/api/workbench/imports/archive/plan",
        files={"file": ("seed.aiida", archive_bytes, "application/octet-stream")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["test_run"] is True
    # 统计字段无法可靠提取时为 None，但文件大小一定 > 0
    assert body["size_bytes"] > 0


def test_archive_import_execute(lead_client, make_structure):
    archive_bytes = _make_archive(make_structure)
    resp = lead_client.post(
        "/api/workbench/imports/archive/execute",
        files={"file": ("seed.aiida", archive_bytes, "application/octet-stream")},
        data={"merge_mode": "none"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["imported"] is True
    # new_nodes 在同 profile 重复导入时可能为 0（节点已存在），此处仅校验字段存在
    assert "new_nodes" in body["report"]
    assert body["report"]["new_nodes"] >= 0
    assert body["report"]["import_group_pk"] is not None
