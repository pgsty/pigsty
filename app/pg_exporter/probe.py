"""Probe a local exporter using the resolved Compose configuration on stdin."""
import json
import subprocess
import sys

service = json.load(sys.stdin)["services"]["pg_exporter"]
port = service["ports"][0]
host = port.get("host_ip") or "127.0.0.1"
host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
if ":" in host:
    host = f"[{host}]"
url = f"http://{host}:{port['published']}"
args = ["curl", "--noproxy", "*", "-fsS", "--max-time", "5"]
if sys.argv[1] == "health":
    path = "/up"
    args += ["--retry", "30", "--retry-delay", "1", "--retry-connrefused", "--retry-max-time", "60"]
else:
    path = service["environment"].get("PG_EXPORTER_TELEMETRY_PATH", "/metrics").replace("$$", "$")
sys.exit(subprocess.call([*args, url + path]))
