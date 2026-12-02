import os
import shutil
import subprocess
from urllib.parse import urlparse


def run_nmap_scan(site, output_folder, top_ports=False):
    if shutil.which("nmap") is None:
        print("nmap not found, skipping port scan")
        return

    parsed = urlparse(site)
    host = parsed.netloc.split(":")[0] or parsed.path.strip("/")
    args = ["nmap", "-sV"]
    if top_ports:
        args += ["--top-ports", "1000"]
    args.append(host)
    print(f"Running {' '.join(args)}")

    try:
        result = subprocess.run(
            args,
            capture_output=True, text=True, timeout=600,
        )
    except subprocess.TimeoutExpired:
        print("  -> nmap timed out")
        return

    os.makedirs(output_folder, exist_ok=True)
    out_path = os.path.join(output_folder, "nmap.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(result.stdout)
        if result.stderr:
            f.write("\n--- stderr ---\n" + result.stderr)
    print(f"nmap output saved: {out_path}")

    for line in result.stdout.splitlines():
        if "Nmap scan report" in line or "/open" in line or line.startswith("PORT"):
            print(f"  {line.strip()}")
