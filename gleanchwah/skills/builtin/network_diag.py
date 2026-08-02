"""network_diag - Network diagnostic tools"""

skill_meta = {
    "name": "network_diag",
    "description": "Ping, DNS lookup, traceroute, port scan",
    "category": "system",
    "version": "1.0.1",
}

import os  # noqa: E402
import socket  # noqa: E402
import subprocess  # noqa: E402


async def execute(args: dict, context: dict) -> str:
    action = args.get("action", "ping")
    target = args.get("target", "8.8.8.8")
    results = []
    try:
        if action == "ping":
            # Windows uses `ping -n <count>`; POSIX uses `ping -c <count>`.
            count_flag = "-n" if os.name == "nt" else "-c"
            proc = subprocess.run(
                ["ping", count_flag, "4", target], capture_output=True, text=True, timeout=15
            )
            results.append(proc.stdout[-500:] if proc.stdout else proc.stderr[-200:])
        elif action == "dns":
            infos = socket.getaddrinfo(target, 80)
            addrs = [addr[4][0] for addr in infos[:5]]
            results.append(f"DNS records for {target}: {addrs}")
        elif action == "port":
            host, port = target.split(":") if ":" in target else (target, 80)
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(3)
            c = s.connect_ex((host, int(port)))
            s.close()
            results.append(f"Port {port} on {host}: {'OPEN' if c == 0 else 'CLOSED'}")
        else:
            results.append(f"Unknown action: {action}")
    except Exception as e:
        results.append(f"Error: {e}")
    return "\n".join(results)
