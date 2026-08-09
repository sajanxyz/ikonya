

from __future__ import annotations

import psutil

from system.process_manager import ProcessManager


class SystemHealthAgent:
    

    def __init__(self, processes: ProcessManager | None = None) -> None:
        self._processes = processes or ProcessManager()

    def diagnose(self) -> str:
        
        cpu = psutil.cpu_percent(interval=0.3)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        top = self._processes.running(5)
        findings = [f"CPU is {cpu:.0f}%, memory is {memory.percent:.0f}%, and disk usage is {disk.percent:.0f}%."]
        if top:
            findings.append("Largest running processes: " + ", ".join(f"{item.name} ({item.memory_mb:.0f} MB)" for item in top) + ".")
        if cpu >= 85 or memory.percent >= 85:
            findings.append("The system is under resource pressure; closing an unneeded high-memory process may help.")
        if disk.percent >= 90:
            findings.append("Storage is nearly full; run a cleanup scan before deleting anything.")
        return " ".join(findings)


_health = SystemHealthAgent()


def diagnose_system_health() -> str:
    return _health.diagnose()


def list_running_processes() -> str:
    processes = _health._processes.running()
    return "\n".join(f"{item.name} (PID {item.pid}, {item.memory_mb:.0f} MB)" for item in processes) or "No processes were listed."


def stop_process(name_or_pid: str) -> str:
    return _health._processes.terminate(name_or_pid)
