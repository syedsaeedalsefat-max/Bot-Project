"""Real-time host telemetry collector for /sysinfo."""

from __future__ import annotations

import platform
import shutil
from dataclasses import dataclass

import psutil


@dataclass(frozen=True)
class HostTelemetry:
    os_identifier: str
    architecture: str
    python_version: str
    memory_used_gb: float
    memory_total_gb: float
    memory_percent: float
    disk_used_gb: float
    disk_total_gb: float
    disk_percent: float
    pipeline_state: str


def collect_sysinfo(pipeline_state: str) -> HostTelemetry:
    """Gather real-time host OS, architecture, Python, memory, disk, and pipeline state."""
    vm = psutil.virtual_memory()
    try:
        du = psutil.disk_usage("/")
        disk_total = du.total
        disk_used = du.used
        disk_percent = du.percent
    except OSError:
        usage = shutil.disk_usage("/")
        disk_total = usage.total
        disk_used = usage.used
        disk_percent = round((disk_used / disk_total) * 100, 1) if disk_total else 0.0

    gb = 1024**3
    return HostTelemetry(
        os_identifier=f"{platform.system()} {platform.release()}",
        architecture=platform.machine() or "unknown",
        python_version=platform.python_version(),
        memory_used_gb=round(vm.used / gb, 2),
        memory_total_gb=round(vm.total / gb, 2),
        memory_percent=round(vm.percent, 1),
        disk_used_gb=round(disk_used / gb, 2),
        disk_total_gb=round(disk_total / gb, 2),
        disk_percent=round(disk_percent, 1),
        pipeline_state=pipeline_state,
    )


def format_sysinfo_message(telemetry: HostTelemetry) -> str:
    """Format HostTelemetry into a clean, readable Telegram status message."""
    state_icon = "🟢" if telemetry.pipeline_state == "IDLE" else "🟡"
    return (
        "🖥️ *System Health & Telemetry*\n\n"
        f"• *OS:* `{telemetry.os_identifier}`\n"
        f"• *Architecture:* `{telemetry.architecture}`\n"
        f"• *Python:* `{telemetry.python_version}`\n"
        f"• *Memory Usage:* `{telemetry.memory_used_gb} / {telemetry.memory_total_gb} GB` "
        f"(`{telemetry.memory_percent}%`)\n"
        f"• *Disk Usage:* `{telemetry.disk_used_gb} / {telemetry.disk_total_gb} GB` "
        f"(`{telemetry.disk_percent}%`)\n"
        f"• *Pipeline State:* {state_icon} `{telemetry.pipeline_state}`"
    )
