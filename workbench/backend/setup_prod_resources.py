"""为 workbench-prod 配置可提交 ArithmeticAddCalculation 的 Computer + Code（一次性）。

连 aiida-prod（psql_dos profile + RabbitMQ）。提供 local Computer 与 core.arithmetic.add Code，
使真实 aiida.engine.submit / kill running 可演示。
"""
from __future__ import annotations

import prod_profile  # noqa: F401  加载 workbench-prod profile

from aiida import orm
from aiida.orm import Computer, QueryBuilder


def ensure_test_computer() -> Computer:
    """建一个 core.local transport + core.direct scheduler 的 localhost Computer。"""
    existing = QueryBuilder().append(Computer, filters={"label": "localhost-test"}).first()
    if existing:
        return existing[0]
    comp = Computer(
        label="localhost-test",
        hostname="localhost",
        description="workbench 测试用本机 Computer（aiida-prod 环境）",
        transport_type="core.local",
        scheduler_type="core.direct",
        workdir="/tmp/aiida_workbench",
    )
    comp.store()
    try:
        comp.configure()
    except Exception:  # noqa: BLE001  core.local 可能无需配置
        pass
    return comp


def ensure_arithmetic_code(computer: Computer) -> None:
    """装 core.arithmetic.add 的 InstalledCode。"""
    if QueryBuilder().append(orm.InstalledCode, filters={"label": "add-test"}).first():
        return
    code = orm.InstalledCode(
        label="add-test",
        computer=computer,
        filepath_executable="/usr/bin/python3",  # 占位；ArithmeticAdd 由神插件在 sandbox 计算
        default_calc_job_plugin="core.arithmetic.add",
    )
    code.store()


if __name__ == "__main__":
    comp = ensure_test_computer()
    ensure_arithmetic_code(comp)
    print(f"Computer: {comp.label}")
    print(f"Codes: {QueryBuilder().append(orm.Code).count()}")