"""异步提交封装：在配置了 RabbitMQ broker 的 profile 上真实 submit（daemon 化），
calcfunction / 无 broker 环境降级为 run_get_node 同步执行。

设计说明
--------
- ``aiida.engine`` 的 ``submit`` 仅支持 Process 类（CalcJob/WorkChain）；calcfunction/
  workfunction 调 submit 会被 ``runner.submit`` 的断言拒绝（"Cannot submit a process
  function"，见 aiida/engine/runners.py）。
- dev/test 用 core.sqlite_dos profile 无 broker（``process_control.backend=None``），没有
  daemon 消费，无法真实 submit。此时走 run_get_node 同步降级。
- prod（``core.rabbitmq`` broker）对真实 CalcJob/WorkChain 模板 → ``runner.submit`` 立即
  返回 ProcessNode（状态 created/waiting），不等待计算完成；对 calcfunction 模板仍同步降级。

现有 relax/bands 模板均为 calcfunction 且 dev profile 无 broker，故当前一律走同步降级路径；
prod 上接入真实 CalcJob/WorkChain 模板并向 :func:`submit_run` 传入其 Process 类后即自动异步化。
"""

from __future__ import annotations

from typing import Any

from aiida.orm import ProcessNode


def is_async_capable() -> bool:
    """当前 profile 是否具备异步提交能力（配置了 rabbitmq broker）。

    :return: True 当且仅当 profile 的 process_control_backend 为 ``core.rabbitmq``。
    """
    from aiida.manage.configuration import get_profile

    profile = get_profile()
    if profile is None:
        return False
    return profile.process_control_backend == "core.rabbitmq"


def submit_async(process_cls: Any, **inputs: Any) -> ProcessNode:
    """真实异步提交，立即返回 ProcessNode（不等待计算结束）。

    :param process_cls: Process 类（CalcJob/WorkChain）或其 builder。inputs 须为 AiiDA 就绪
        的节点/值（calcfunction 的 parameters 包装由调用方完成）。
    :raises RuntimeError: 提交失败——含 calcfunction 不可 submit（``is_process_function`` 为真）、
        broker 不可用等。调用方应捕获并降级为 :func:`submit_sync_fallback`。
    """
    from aiida.engine.utils import is_process_function
    from aiida.manage.manager import get_manager

    # calcfunction/workfunction 不可 submit（runner.submit 会断言失败），提前抛明确错误，
    # 不依赖 AssertionError（可被 -O 关闭），便于调用方稳定捕获降级。
    if is_process_function(process_cls):
        msg = "calcfunction/workfunction 不可 submit，请改用 submit_sync_fallback"
        raise RuntimeError(msg)

    runner = get_manager().get_runner()
    try:
        node = runner.submit(process_cls, **inputs)
    except Exception as exc:  # noqa: BLE001  统一抛明确错误供调用方降级
        msg = f"异步提交失败: {exc}"
        raise RuntimeError(msg) from exc
    return node


def submit_sync_fallback(template_id: str, inputs: dict) -> tuple[Any, ProcessNode]:
    """降级：用 run_get_node 同步执行（dev 无 broker / calcfunction 模板）。

    :return: ``(outputs, process_node)``，与 ``templates_registry.run_template`` 一致。
    """
    from .templates_registry import run_template

    return run_template(template_id, inputs)


def submit_run(
    template_id: str,
    inputs: dict,
    process_cls: Any | None = None,
) -> tuple[Any, ProcessNode, str]:
    """按能力与模板类型选择提交方式，统一返回 ``(outputs, node, mode)``。

    - 有 broker 且提供了可 submit 的 Process 类 → 异步 submit（``mode="async"``）；
      submit 失败时优雅降级为同步（``mode="sync_fallback"``），不让请求 500。
    - 否则（无 broker / calcfunction / 未提供 process_cls）→ 同步 run_get_node（``mode="sync"``）。

    :param template_id: 模板 id（同步降级路径用）。
    :param inputs: ``{port_name: node, "parameters": dict}``。
    :param process_cls: 可选的 Process 类；为 None 或 calcfunction 时无法异步。
    :return: ``(outputs, node, mode)``，``mode`` ∈ ``{"async", "sync", "sync_fallback"}``。
        异步路径 ``outputs`` 为 None（计算尚未完成）。
    """
    if is_async_capable() and process_cls is not None:
        try:
            node = submit_async(process_cls, **inputs)
        except RuntimeError:
            # submit 失败（calcfunction 误传 / broker 异常）→ 降级同步，保证请求不 500
            outputs, node = submit_sync_fallback(template_id, inputs)
            return outputs, node, "sync_fallback"
        return None, node, "async"
    outputs, node = submit_sync_fallback(template_id, inputs)
    return outputs, node, "sync"
