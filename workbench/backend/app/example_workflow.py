"""MVP 内置示例流程（calcfunction）。

目的：在没有外部 Computer/Code（如 QE）时，仍可用真实 AiiDA provenance 跑通
"结构弛豫 → 能带计算" 金丝雀闭环。calcfunction 同步执行、自动记录完整输入输出与链接。

真实部署应将这些模板替换为 WorkChain + CalcJob（调用 QE 等真实软件）；
本模块仅用于 MVP 闭环演示与测试，架构上模板可动态发现、不绑定此处实现。
"""

from __future__ import annotations

import numpy as np
from aiida import orm
from aiida.engine import ExitCode, calcfunction


@calcfunction
def relax_structure(structure: orm.StructureData, parameters: orm.Dict):
    """结构弛豫占位：返回结构的一个新副本（代表弛豫后结构 v1）。

    parameters 可含 "scale" 对晶胞做缩放，以体现真实变化。
    返回具名 dict 以固定输出链接标签。
    """
    scaled = float(parameters.get_dict().get("scale", 1.0))
    clone = structure.clone()
    if scaled != 1.0:
        clone.set_cell(np.array(clone.cell) * scaled)
    return {"relaxed_structure": clone}


@calcfunction
def compute_bands(relaxed_structure: orm.StructureData, parameters: orm.Dict):
    """能带计算占位：生成一个简单 BandsData。

    parameters 含 "fail": true 时以 ExitCode 优雅失败（不抛异常，节点正常记录为 failed，
    exit_status=307），用于演示失败诊断（金丝雀验收第 3 步）。
    """
    params = parameters.get_dict()
    if params.get("fail"):
        return ExitCode(307, "能带计算失败：演示用人为异常（exit-equivalent）")

    kpoints = np.array([[0.0, 0.0, 0.0], [0.5, 0.0, 0.0], [0.5, 0.5, 0.0], [0.5, 0.5, 0.5]])
    bands = orm.BandsData()
    bands.set_kpoints(kpoints)
    nbands = int(params.get("nbands", 3))
    bands.set_bands(np.arange(1, nbands + 1) * np.ones((len(kpoints), nbands)))
    return {"bands": bands}
