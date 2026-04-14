"""System monitoring using psutil, GPUtil, etc."""

import psutil
from datetime import datetime

class SystemMonitor:
    def __init__(self):
        self.start_time = datetime.now()
    
    def get_status(self):
        cpu = psutil.cpu_percent(interval=0.5)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        battery = psutil.sensors_battery()
        
        # GPU info if available
        gpu_loads = []
        try:
            import GPUtil
            gpus = GPUtil.getGPUs()
            gpu_loads = [g.load*100 for g in gpus]
        except:
            pass
        
        # Network info
        net = psutil.net_io_counters()
        net_sent = net.bytes_sent / (1024**3)
        net_recv = net.bytes_recv / (1024**3)
        
        uptime_seconds = (datetime.now() - self.start_time).total_seconds()
        uptime_hours = uptime_seconds / 3600
        
        status = {
            "cpu_usage": cpu,
            "memory_usage": mem.percent,
            "memory_available_gb": mem.available // (1024**3),
            "disk_usage": disk.percent,
            "disk_free_gb": disk.free // (1024**3),
            "battery_percent": battery.percent if battery else None,
            "power_plugged": battery.power_plugged if battery else None,
            "gpu_usage": gpu_loads,
            "uptime_hours": uptime_hours,
            "network_sent_gb": net_sent,
            "network_recv_gb": net_recv
        }
        return status
    
    def get_formatted_status(self) -> str:
        s = self.get_status()
        text = f"CPU: {s['cpu_usage']}%, RAM: {s['memory_usage']}%, Disk: {s['disk_usage']}%"
        if s['battery_percent'] is not None:
            text += f", Battery: {s['battery_percent']}%"
            if not s['power_plugged']:
                text += " (unplugged)"
        if s['gpu_usage']:
            text += f", GPU: {s['gpu_usage'][0]:.0f}%"
        text += f", Uptime: {s['uptime_hours']:.1f}h"
        return text

_monitor = None
def get_monitor():
    global _monitor
    if _monitor is None:
        _monitor = SystemMonitor()
    return _monitor