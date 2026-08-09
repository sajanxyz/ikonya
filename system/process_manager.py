

from __future__ import annotations

from dataclasses import dataclass

import psutil


@dataclass(frozen=True, slots=True)
class ProcessInfo:
    pid: int
    name: str
    memory_mb: float
    cpu_percent: float


class ProcessManager:
    

    def running(self, limit: int = 20) -> list[ProcessInfo]:
        processes: list[ProcessInfo] = []
        for process in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                memory = process.info["memory_info"].rss / (1024 * 1024)
                processes.append(ProcessInfo(process.info["pid"], process.info["name"] or "unknown", memory, process.cpu_percent(None)))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return sorted(processes, key=lambda item: item.memory_mb, reverse=True)[:limit]

    def terminate(self, name_or_pid: str) -> str:
        
        matches = []
        for process in psutil.process_iter(["pid", "name"]):
            try:
                if str(process.info["pid"]) == name_or_pid or name_or_pid.casefold() in (process.info["name"] or "").casefold():
                    matches.append(process)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        if not matches:
            return f"No running process matched '{name_or_pid}'."
        for process in matches:
            process.terminate()
        _, alive = psutil.wait_procs(matches, timeout=5)
        for process in alive:
            process.kill()
        return f"Stopped {len(matches)} process(es) matching '{name_or_pid}'."
