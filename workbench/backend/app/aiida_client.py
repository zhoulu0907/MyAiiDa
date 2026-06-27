"""AiiDA 边界层。

所有对 AiiDA 的访问（ORM / QueryBuilder / Group / ProcessSpec / submit /
archive / Computer / Code / comments）必须经此模块封装，便于：
- 集中 profile 加载；
- 统一异常转译为业务错误码；
- 防止凭据/密钥泄露到外部。
"""

from __future__ import annotations

import signal as _signal
import threading as _threading

# 兼容垫片：AiiDA 进程运行器在非 daemon runner 时会安装 SIGINT 处理器以支持中断，
# 但 signal.signal() 仅允许在主线程调用。FastAPI 请求端点运行在线程池工作线程中，
# 直接运行 AiiDA 流程会抛 "signal only works in main thread"。
# 在非主线程中对中断类信号（SIGINT/SIGTERM）的安装改为 no-op：工作线程本就无法
# 作为进程信号入口，跳过不影响流程执行（仅无法经 SIGINT 中断工作线程内的流程）。
_orig_signal = _signal.signal


def _worker_safe_signal(signum, handler, *args, **kwargs):
    if _threading.current_thread() is not _threading.main_thread() and signum in (
        _signal.SIGINT,
        getattr(_signal, "SIGTERM", None),
    ):
        return _signal.SIG_DFL
    return _orig_signal(signum, handler, *args, **kwargs)


_signal.signal = _worker_safe_signal


from aiida.manage.configuration import get_profile, load_profile  # noqa: E402


class AiidaNotReadyError(RuntimeError):
    """AiiDA profile 未就绪。"""


def ensure_profile():
    """确保已加载 AiiDA profile，返回当前 profile。

    已加载则直接返回；否则按配置加载指定或默认 profile。
    测试中由 conftest 预先加载临时 profile，此处感知即可。
    """
    profile = get_profile()
    if profile is not None:
        return profile

    # 延迟导入避免循环
    from .config import settings

    if settings.aiida_profile:
        load_profile(settings.aiida_profile, allow_switch=True)
    else:
        load_profile(allow_switch=True)
    profile = get_profile()
    if profile is None:  # pragma: no cover - 防御
        msg = "No AiiDA profile could be loaded"
        raise AiidaNotReadyError(msg)
    return profile


def is_ready() -> bool:
    """profile 是否已加载且可用。"""
    try:
        return ensure_profile() is not None
    except Exception:
        return False
