"""MVP 方案模板注册表。

真实实现应通过 WorkflowFactory / entry points 动态发现 + template_metadata。
MVP 内置两个 calcfunction 模板（结构弛豫、能带计算）跑通金丝雀闭环。
"""

from __future__ import annotations

from typing import Any

# 每个模板定义：id、业务名、流程类型、端口（用于生成表单 schema）、元数据
TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "relax",
        "name": "结构弛豫",
        "process_type": "calcfunction",
        "entry_point": "app.example_workflow.relax_structure",
        "version": "1.0",
        "scenario": "对晶体结构进行弛豫，获得平衡晶格",
        "estimated_cost": "低（内置示例，无外部计算）",
        "prerequisites": "需要一个 StructureData 输入",
        "ports": [
            {"name": "structure", "type": "data:StructureData", "required": True, "label": "初始结构", "widget": "data-asset"},
            {
                "name": "parameters",
                "type": "data:Dict",
                "required": True,
                "label": "弛豫参数",
                "widget": "form",
                "fields": [
                    {"name": "scale", "type": "float", "default": 1.0, "unit": "", "help": "晶胞缩放因子（演示）"},
                ],
            },
        ],
    },
    {
        "id": "bands",
        "name": "能带计算",
        "process_type": "calcfunction",
        "entry_point": "app.example_workflow.compute_bands",
        "version": "1.0",
        "scenario": "基于弛豫结构计算能带",
        "estimated_cost": "低（内置示例，无外部计算）",
        "prerequisites": "需要一个弛豫后的 StructureData 输入",
        "ports": [
            {"name": "relaxed_structure", "type": "data:StructureData", "required": True, "label": "弛豫结构", "widget": "data-asset"},
            {
                "name": "parameters",
                "type": "data:Dict",
                "required": True,
                "label": "能带参数",
                "widget": "form",
                "fields": [
                    {"name": "nbands", "type": "int", "default": 3, "unit": "", "help": "能带数（演示）"},
                    {"name": "fail", "type": "bool", "default": False, "unit": "", "help": "演示失败（置 true 触发人为异常）"},
                ],
            },
        ],
    },
]


def get_template(template_id: str) -> dict | None:
    for t in TEMPLATES:
        if t["id"] == template_id:
            return t
    return None


def run_template(template_id: str, inputs: dict):
    """执行模板（calcfunction 同步运行，返回 (outputs, process_node)）。

    inputs: {port_name: value}，data 端口为 aiida 节点，parameters 为 dict。
    """
    from aiida import orm

    if template_id == "relax":
        from .example_workflow import relax_structure

        return relax_structure.run_get_node(structure=inputs["structure"], parameters=orm.Dict(inputs["parameters"]))
    if template_id == "bands":
        from .example_workflow import compute_bands

        return compute_bands.run_get_node(
            relaxed_structure=inputs["relaxed_structure"], parameters=orm.Dict(inputs["parameters"])
        )
    msg = f"Unknown template: {template_id}"
    raise ValueError(msg)
