"""system_info - Get CPU, memory, disk, and process information."""

from __future__ import annotations

from typing import Any

skill_meta = {
    "name": "system_info",
    "description": "Get CPU, memory, disk, and process information",
    "category": "system",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Query system information.

    Actions:
      - overview: CPU, memory, disk summary (default)
      - cpu: CPU details
      - memory: Memory usage details
      - disk: Disk usage
      - processes: Top processes by CPU/memory
      - network: Network interfaces
      - all: All available info

    Args:
      - action (str): Info type (default "overview")
      - top_n (int): Number of processes to show (default 10)
      - sort_by (str): Process sort: "cpu" or "memory" (default "cpu")
    """
    action = args.get("action", "overview")
    logger = context.get("logger")

    if logger:
        logger.debug("system_info: action=%s", action)

    try:
        import psutil

        if action == "overview":
            return _overview(psutil, logger)
        elif action == "cpu":
            return _cpu_info(psutil, logger)
        elif action == "memory":
            return _memory_info(psutil, logger)
        elif action == "disk":
            return _disk_info(psutil, logger)
        elif action == "processes":
            top_n = int(args.get("top_n", 10))
            sort_by = args.get("sort_by", "cpu")
            return _process_info(psutil, top_n, sort_by, logger)
        elif action == "network":
            return _network_info(psutil, logger)
        elif action == "all":
            parts = [
                _overview(psutil, logger),
                "",
                _cpu_info(psutil, logger),
                "",
                _memory_info(psutil, logger),
                "",
                _disk_info(psutil, logger),
                "",
                _process_info(psutil, 5, "cpu", logger),
            ]
            return "\n".join(parts)
        else:
            return f"❌ Unknown action '{action}'"

    except ImportError:
        return "❌ psutil not installed. Run: pip install psutil"
    except Exception as e:
        return f"❌ system_info error: {e}"


def _overview(psutil: Any, logger: Any) -> str:
    boot_time = psutil.boot_time()
    import datetime

    uptime = datetime.datetime.now() - datetime.datetime.fromtimestamp(boot_time)
    days = uptime.days
    hours = uptime.seconds // 3600

    cpu_percent = psutil.cpu_percent(interval=0.5)
    cpu_count = psutil.cpu_count()
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage("/")

    return (
        f"💻 System Overview\n"
        f"   Hostname: {psutil.os.uname().nodename}\n"
        f"   Uptime: {days}d {hours}h\n"
        f"   CPU: {cpu_count} cores, {cpu_percent}% used\n"
        f"   Memory: {_fmt_bytes(mem.used)} / {_fmt_bytes(mem.total)} ({mem.percent}%)\n"
        f"   Disk (/): {_fmt_bytes(disk.used)} / {_fmt_bytes(disk.total)} ({disk.percent}%)"
    )


def _cpu_info(psutil: Any, logger: Any) -> str:
    freqs = psutil.cpu_freq()
    freq_str = f"{freqs.current:.0f} MHz" if freqs else "N/A"
    per_cpu = psutil.cpu_percent(interval=0.5, percpu=True)

    result = [
        "🖥️ CPU Info",
        f"   Physical cores: {psutil.cpu_count(logical=False)}",
        f"   Logical cores: {psutil.cpu_count(logical=True)}",
        f"   Frequency: {freq_str}",
        f"   Total usage: {psutil.cpu_percent(interval=0.3)}%",
        "",
        "   Per-CPU:",
    ]

    for i, pct in enumerate(per_cpu):
        bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
        result.append(f"     CPU {i}: {pct:5.1f}% {bar}")

    return "\n".join(result)


def _memory_info(psutil: Any, logger: Any) -> str:
    mem = psutil.virtual_memory()
    swap = psutil.swap_memory()

    result = [
        "🧠 Memory Info",
        f"   Total: {_fmt_bytes(mem.total)}",
        f"   Available: {_fmt_bytes(mem.available)}",
        f"   Used: {_fmt_bytes(mem.used)} ({mem.percent}%)",
        f"   Buffers/Cache: {_fmt_bytes(mem.buffers + mem.cached)}",
        "",
        "   Swap:",
        f"   Total: {_fmt_bytes(swap.total)}",
        f"   Used: {_fmt_bytes(swap.used)} ({swap.percent}%)",
    ]
    return "\n".join(result)


def _disk_info(psutil: Any, logger: Any) -> str:
    partitions = psutil.disk_partitions()
    result = ["💾 Disk Info:"]

    for p in partitions:
        try:
            usage = psutil.disk_usage(p.mountpoint)
            bar = "█" * int(usage.percent / 5) + "░" * (20 - int(usage.percent / 5))
            result.append(
                f"   {p.device} mounted at {p.mountpoint} ({p.fstype}):\n"
                f"     {_fmt_bytes(usage.used)} / {_fmt_bytes(usage.total)} ({usage.percent}%) {bar}",
            )
        except PermissionError:
            result.append(f"   {p.device} mounted at {p.mountpoint} ({p.fstype}): (no access)")

    # Disk IO
    io = psutil.disk_io_counters()
    if io:
        result.append(
            f"\n   Disk IO: {_fmt_bytes(io.read_bytes)} read, {_fmt_bytes(io.write_bytes)} written"
        )

    return "\n".join(result)


def _process_info(psutil: Any, top_n: int, sort_by: str, logger: Any) -> str:
    processes = []
    for proc in psutil.process_iter(
        ["pid", "name", "cpu_percent", "memory_percent", "status", "create_time"]
    ):
        try:
            info = proc.info
            processes.append(info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if sort_by == "memory":
        processes.sort(key=lambda p: p.get("memory_percent", 0) or 0, reverse=True)
    else:
        processes.sort(key=lambda p: p.get("cpu_percent", 0) or 0, reverse=True)

    result = [f"📋 Top {top_n} Processes (by {sort_by}):"]
    result.append(f"   {'PID':>6} {'CPU%':>6} {'MEM%':>6} {'Status':>10}  Name")
    result.append(f"   {'-' * 6} {'-' * 6} {'-' * 6} {'-' * 10}  {'-' * 20}")

    for p in processes[:top_n]:
        result.append(
            f"   {p['pid']:>6} "
            f"{p.get('cpu_percent', 0) or 0:>5.1f}% "
            f"{p.get('memory_percent', 0) or 0:>5.1f}% "
            f"{p.get('status', '?') or '?'!s:>10}  "
            f"{p.get('name', '?')[:30]}",
        )

    return "\n".join(result)


def _network_info(psutil: Any, logger: Any) -> str:
    ifaces = psutil.net_if_addrs()
    io = psutil.net_io_counters()

    result = ["🌐 Network Info:"]
    for name, addrs in ifaces.items():
        for addr in addrs:
            if addr.family == 2:  # AF_INET
                result.append(f"   {name}: {addr.address}")
            elif addr.family == 17:  # AF_PACKET (MAC)
                result.append(f"   {name} (MAC): {addr.address}")

    if io:
        result.append(f"\n   Total RX: {_fmt_bytes(io.bytes_recv)}")
        result.append(f"   Total TX: {_fmt_bytes(io.bytes_sent)}")
        result.append(f"   Packets RX: {io.packets_recv}, TX: {io.packets_sent}")

    return "\n".join(result)


def _fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"
