"""模拟数据生成器：量子通信实验室多类型实验流程。

通过事件接入 API 真实建模（边自动生成、逻辑自洽），生成 >1000 条记录。
用法: uv run python seed_data.py
"""

from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app import models  # noqa: F401
from app.db import Base
from app.services.event_processor import ingest_events

DB_URL = "postgresql+psycopg://provenance:provenance@localhost:5432/provenance"
N_TASKS = 28
random.seed(2026)

OWNERS = ["张伟", "李强", "王芳", "刘洋", "陈静", "周磊", "auto_runner"]
SOURCE_SYSTEMS = ["experiment-control", "task-orchestrator", "data-pipeline", "qkd-runner"]

# 任务类型 → 阶段定义 (阶段名, 节点数)
PHASE_DEFS = {
    "cal": [("设备初始化", 1), ("标定实验", 2), ("数据处理", 2), ("结果分析", 1)],
    "qkd": [("链路建立", 1), ("密钥分发", 2), ("误码校验", 1), ("安全分析", 1)],
    "noise": [("环境采集", 1), ("频谱分析", 2), ("报告生成", 1)],
    "ml": [("数据准备", 1), ("模型训练", 2), ("评估验证", 1)],
}
KIND_NAME = {"cal": "量子链路标定", "qkd": "QKD密钥分发", "noise": "噪声特性分析", "ml": "特征模型训练"}
KINDS = list(PHASE_DEFS.keys())

# 每阶段节点的定义：(node_type, 名称, 输出 artifact_type)
NODE_RECIPES = {
    "cal": [
        ("experiment", "环境状态采集", "raw_data"),
        ("experiment", "激光源标定", "raw_data"),
        ("experiment", "探测器响应测量", "raw_data"),
        ("data_process", "波形降噪处理", "processed_data"),
        ("compute", "标定曲线拟合", "processed_data"),
        ("data_process", "标定报告生成", "report"),
    ],
    "qkd": [
        ("experiment", "量子链路对准", "raw_data"),
        ("experiment", "光子探测采集", "raw_data"),
        ("experiment", "基矢测量", "raw_data"),
        ("compute", "密钥筛选与纠错", "processed_data"),
        ("compute", "误码率QBER计算", "processed_data"),
        ("decision", "安全性评估", "report"),
    ],
    "noise": [
        ("experiment", "环境本底采集", "raw_data"),
        ("compute", "功率谱密度分析", "processed_data"),
        ("compute", "本底噪声拟合", "processed_data"),
        ("data_process", "噪声分析报告", "report"),
    ],
    "ml": [
        ("data_process", "训练样本准备", "feature"),
        ("compute", "特征工程", "feature"),
        ("compute", "模型训练", "processed_data"),
        ("compute", "模型评估", "report"),
    ],
}

PARAM_POOL = [
    {"wavelength_nm": 1550, "pulse_rate_mhz": 1000, "exposure_s": 300, "basis": "BB84"},
    {"wavelength_nm": 850, "pulse_rate_mhz": 500, "exposure_s": 120, "basis": "XZ"},
    {"wavelength_nm": 1550, "pulse_rate_mhz": 1000, "exposure_s": 600, "repetitions": 1000},
    {"channel_loss_db": 8.5, "detector_efficiency": 0.22, "dark_count_hz": 50},
]

ERROR_SAMPLES = [
    ("CALIBRATION_DRIFT", "标定参数漂移超出阈值，触发自动重校准"),
    ("DETECTOR_SATURATION", "探测器饱和，入射光强超出动态范围"),
    ("LINK_LOST", "量子链路中断，光纤衰减突增"),
    ("TIMEOUT", "数据采集超时，设备响应异常"),
    ("CLOCK_SKEW", "时序同步偏差，时间对齐失败"),
]


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def gen_task(idx: int, start: datetime) -> tuple[list[dict], str]:
    kind = KINDS[idx % len(KINDS)]
    owner = OWNERS[idx % len(OWNERS)]
    date_tag = start.strftime("%Y%m%d")
    task_id = f"{kind}_{date_tag}_{idx:03d}"
    task_name = f"{KIND_NAME[kind]}-{date_tag}-{idx:03d}"

    events: list[dict] = []
    base = {"source_system": random.choice(SOURCE_SYSTEMS), "trace_id": f"trace_{task_id}"}

    def ev(eid, etype, **kw):
        e = {"event_id": eid, "event_type": etype, "event_time": iso(start), **base, **kw}
        return e

    # 1. 任务创建
    events.append(
        ev(
            f"{task_id}_E_T",
            "TASK_CREATED",
            task_id=task_id,
            operator_id=owner,
            payload={
                "task_name": task_name,
                "task_type": {"cal": "calibration", "qkd": "algorithm_validation", "noise": "hybrid_compute", "ml": "model_training"}[kind],
                "objective": f"执行{KIND_NAME[kind]}流程并记录全链路溯源",
                "owner_id": owner,
            },
        )
    )
    # 2. 注册外部输入 raw 产物
    raw_id = f"raw_{task_id}"
    events.append(
        ev(
            f"{task_id}_E_RAW",
            "ARTIFACT_REGISTERED",
            operator_id=owner,
            artifact_id=raw_id,
            payload={
                "artifact_id": raw_id,
                "artifact_name": f"{task_id}_input_raw.dat",
                "artifact_type": "raw_data",
                "storage_type": "object",
                "storage_uri": f"s3://qkd-lab/raw/{date_tag}/{task_id}_input.dat",
                "checksum": f"{random.randrange(16**16):016x}",
                "size_bytes": random.randint(5_000_000, 200_000_000),
                "owner_id": owner,
                "quality_status": "valid",
            },
        )
    )

    prev_out = raw_id
    node_seq = 0
    recipes = NODE_RECIPES[kind]
    phases = PHASE_DEFS[kind]

    # 3. 阶段 + 节点流水线
    for ph_idx, (ph_name, n_count) in enumerate(phases):
        ph_id = f"{task_id}_P{ph_idx}"
        start = start + timedelta(minutes=5 + ph_idx * 10)
        events.append(
            ev(
                f"{task_id}_E_P{ph_idx}",
                "PHASE_STARTED",
                task_id=task_id,
                phase_id=ph_id,
                payload={"phase_name": ph_name, "phase_order": ph_idx},
            )
        )
        for n in range(n_count):
            node_seq += 1
            recipe_idx = min(node_seq - 1, len(recipes) - 1)
            ntype, nname, out_type = recipes[recipe_idx]
            nid = f"{task_id}_N{node_seq}"
            n_start = start + timedelta(minutes=2 * node_seq)
            fail = random.random() < 0.08

            if fail:
                err_code, err_msg = random.choice(ERROR_SAMPLES)
                events.append(
                    ev(
                        f"{task_id}_E_N{node_seq}",
                        "NODE_FAILED",
                        task_id=task_id,
                        phase_id=ph_id,
                        node_id=nid,
                        operator_id=owner,
                        payload={
                            "node_type": ntype,
                            "node_name": nname,
                            "error_code": err_code,
                            "error_message": err_msg,
                            "runtime": {"start_time": iso(n_start), "end_time": iso(n_start + timedelta(seconds=random.randint(5, 120)))},
                        },
                    )
                )
                # 失败节点不产出，下游复用上游成功产物
                continue

            out_id = f"{out_type.split('_')[0]}_{task_id}_N{node_seq}"
            out_name = f"{task_id}_{nname}_{node_seq}.{ 'csv' if out_type == 'processed_data' else 'json' if out_type == 'feature' else 'pdf'}"
            runtime_s = random.randint(10, 600)
            quality = random.choices(["valid", "warning", "incomplete"], weights=[80, 12, 8])[0]
            events.append(
                ev(
                    f"{task_id}_E_N{node_seq}",
                    "NODE_FINISHED",
                    task_id=task_id,
                    phase_id=ph_id,
                    node_id=nid,
                    operator_id=owner,
                    payload={
                        "status": "success",
                        "node_type": ntype,
                        "node_name": nname,
                        "inputs": [{"artifact_id": prev_out, "artifact_type": "raw_data"}],
                        "outputs": [
                            {
                                "artifact_id": out_id,
                                "artifact_name": out_name,
                                "artifact_type": out_type,
                                "storage_type": "object",
                                "storage_uri": f"s3://qkd-lab/{out_type}/{date_tag}/{out_id}",
                                "checksum": f"{random.randrange(16**16):016x}",
                                "size_bytes": random.randint(50_000, 50_000_000),
                                "quality_status": quality,
                            }
                        ],
                        "derived_from": [prev_out],
                        "runtime": {
                            "start_time": iso(n_start),
                            "end_time": iso(n_start + timedelta(seconds=runtime_s)),
                        },
                    },
                )
            )
            prev_out = out_id

            # 随机绑定参数集（每任务扰动，避免过度去重）
            if random.random() < 0.55:
                params = dict(random.choice(PARAM_POOL))
                params["exposure_s"] = params.get("exposure_s", 300) + random.randint(-30, 90)
                params["repetition"] = random.randint(1, 100)
                params["run_tag"] = task_id
                events.append(
                    ev(
                        f"{task_id}_E_PAR{node_seq}",
                        "PARAMETER_USED",
                        node_id=nid,
                        payload={
                            "parameter_set_id": f"PS_{task_id}_N{node_seq}",
                            "name": f"{KIND_NAME[kind]}参数集",
                            "parameters": params,
                            "created_by": owner,
                        },
                    )
                )
            # 随机绑定配置快照（版本/设备随机，体现环境差异）
            if random.random() < 0.4:
                cs_id = f"CS_{task_id}_N{node_seq}"
                events.append(
                    ev(
                        f"{task_id}_E_CS{node_seq}",
                        "CONFIG_SNAPSHOT_CREATED",
                        node_id=nid,
                        config_snapshot_id=cs_id,
                        payload={
                            "snapshot_time": iso(n_start),
                            "hardware_topology": {
                                "laser": f"L{random.randint(1, 3)}-1550",
                                "detector": f"SSPD-D{random.randint(1, 4)}",
                                "modulator": f"M-Z-{random.randint(2, 4)}",
                            },
                            "software_versions": {
                                "qkd_sw": f"2.{random.randint(0, 5)}.{random.randint(0, 9)}",
                                "firmware": f"1.{random.randint(5, 9)}.{random.randint(0, 9)}",
                                "daq": "0.9.2",
                            },
                            "control_parameters": {"sync_mode": random.choice(["auto", "manual"]), "gate_ns": round(random.uniform(0.8, 1.5), 2)},
                            "created_by": owner,
                        },
                    )
                )
            # 随机绑定状态窗口（实验节点更可能，部分异常）
            if ntype == "experiment" or random.random() < 0.3:
                sw_id = f"SW_{task_id}_N{node_seq}"
                abnormal = random.random() < 0.15
                flags = {} if not abnormal else {"vibration": True} if random.random() < 0.5 else {"temperature": True}
                summary = {
                    "temperature": {"avg": round(random.uniform(22.5, 23.8), 2), "abnormal": "temperature" in flags},
                    "vibration": {"avg": round(random.uniform(0.01, 0.18), 3), "abnormal": "vibration" in flags},
                    "detector_status": {"error_count": random.randint(0, 3), "warning_count": random.randint(0, 5)},
                }
                events.append(
                    ev(
                        f"{task_id}_E_SW{node_seq}",
                        "STATE_WINDOW_ALIGNED",
                        node_id=nid,
                        state_window_id=sw_id,
                        target_type="node",
                        target_id=nid,
                        payload={
                            "start_time": iso(n_start),
                            "end_time": iso(n_start + timedelta(seconds=runtime_s if not fail else 60)),
                            "abnormal_flags": flags,
                            "snapshot_summary": summary,
                        },
                    )
                )

        events.append(
            ev(
                f"{task_id}_E_PF{ph_idx}",
                "PHASE_FINISHED",
                task_id=task_id,
                phase_id=ph_id,
                payload={"status": "success" if random.random() > 0.1 else "failed"},
            )
        )

    # 4. 任务结束
    task_status = "success" if random.random() > 0.12 else "failed"
    events.append(
        ev(
            f"{task_id}_E_TF",
            "TASK_FINISHED",
            task_id=task_id,
            payload={"status": task_status},
        )
    )
    return events, task_id


def main():
    eng = create_engine(DB_URL)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    Session = sessionmaker(bind=eng)
    db = Session()

    base = datetime(2026, 1, 6, 9, 0, 0, tzinfo=timezone.utc)
    all_task_ids = []
    total_events = 0
    for i in range(N_TASKS):
        start = base + timedelta(hours=5 * i + random.randint(0, 3))
        events, task_id = gen_task(i, start)
        ingest_events(db, events)
        all_task_ids.append(task_id)
        total_events += len(events)
        if (i + 1) % 5 == 0:
            print(f"  已生成 {i + 1}/{N_TASKS} 个任务，累计事件 {total_events}")

    db.close()

    # 统计
    print("\n=== 模拟数据生成完成 ===")
    tables = [
        ("Task 任务", models.Task),
        ("Phase 阶段", models.Phase),
        ("ExecutionNode 执行节点", models.ExecutionNode),
        ("ExperimentRun 实验运行", models.ExperimentRun),
        ("DataArtifact 数据产物", models.DataArtifact),
        ("ParameterSet 参数集", models.ParameterSet),
        ("ConfigSnapshot 配置快照", models.ConfigSnapshot),
        ("StateTimeWindow 状态窗口", models.StateTimeWindow),
        ("ProvenanceEdge 追溯边", models.ProvenanceEdge),
        ("RawEvent 原始事件", models.RawEvent),
    ]
    grand = 0
    for label, model in tables:
        n = db.execute(select(func.count()).select_from(model)).scalar()
        # 重新拿一个 session 统计（上面 close 了）
        s2 = Session()
        n = s2.execute(select(func.count()).select_from(model)).scalar()
        s2.close()
        print(f"  {label:24s}: {n}")
        grand += n
    print(f"  {'合计':24s}: {grand}")
    print(f"\n提交事件总数: {total_events}")
    print(f"任务总数: {len(all_task_ids)}")
    print(f"\n示例任务（可在前端 /task/<id> 访问）: {all_task_ids[:3]}")
    print(f"示例任务（末尾）: {all_task_ids[-2:]}")


if __name__ == "__main__":
    sys.exit(main() or 0)
