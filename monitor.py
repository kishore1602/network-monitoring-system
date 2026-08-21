import csv
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from dotenv import load_dotenv
from netmiko import ConnectHandler

import alerts

load_dotenv()

DEVICES = [
    {"name": "CORE1", "host": "192.168.109.11", "ping_target": "4.4.4.4"},
    {"name": "CORE2", "host": "192.168.109.12", "ping_target": "3.3.3.3"},
    {"name": "DIST1", "host": "192.168.109.13", "ping_target": "2.2.2.2"},
    {"name": "DIST2", "host": "192.168.109.14", "ping_target": "1.1.1.1"},
]

USERNAME = os.getenv("NET_USERNAME")
PASSWORD = os.getenv("NET_PASSWORD")
CSV_FILE = "network_status.csv"
HEADERS = [
    "timestamp", "device", "interface", "status",
    "in_mbps", "out_mbps",
    "cpu_percent", "packet_loss_pct", "avg_rtt_ms",
    "ospf_neighbors",
]
POLL_INTERVAL = 30
PING_COUNT = 20

if not USERNAME or not PASSWORD:
    raise SystemExit("Missing NET_USERNAME or NET_PASSWORD - check your .env file")


def parse_cpu(raw):
    for line in raw.splitlines():
        if line.strip().startswith("%Cpu(s):"):
            for part in line.split(","):
                if part.strip().endswith("id"):
                    return round(100.0 - float(part.strip().split()[0]), 1)
    return ""


def parse_rates(raw):
    rates = {}
    for line in raw.splitlines():
        parts = line.split()
        if len(parts) >= 8 and parts[0].startswith(("Et", "Ma")):
            rates[parts[0]] = (parts[2], parts[5])
    return rates


def parse_ping(raw):
    loss = ""
    rtt = ""
    for line in raw.splitlines():
        if "packet loss" in line:
            for part in line.split(","):
                if "packet loss" in part:
                    loss = float(part.strip().split("%")[0])
        if line.startswith("rtt "):
            rtt = float(line.split("=")[1].strip().split("/")[1])
    return loss, rtt


def poll_device(device):
    rows = []
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        connection = ConnectHandler(
            device_type="arista_eos",
            host=device["host"],
            username=USERNAME,
            password=PASSWORD,
            conn_timeout=10,
            banner_timeout=10,
            auth_timeout=10,
        )

        interfaces = connection.send_command("show interfaces status", use_textfsm=True, read_timeout=15)
        neighbors = connection.send_command("show ip ospf neighbor", use_textfsm=True, read_timeout=15)
        cpu_raw = connection.send_command("show processes top once", read_timeout=15)
        rates_raw = connection.send_command("show interfaces counters rates", read_timeout=15)
        ping_raw = connection.send_command(
            f"ping {device['ping_target']} repeat {PING_COUNT}", read_timeout=40
        )
        connection.disconnect()

        cpu = parse_cpu(cpu_raw)
        rates = parse_rates(rates_raw)
        loss, rtt = parse_ping(ping_raw)
        neighbor_count = len(neighbors)

        for interface in interfaces:
            port = interface["port"]
            if port == "Ma1":
                continue
            in_mbps, out_mbps = rates.get(port, ("", ""))
            rows.append([
                timestamp, device["name"], port, interface["status"],
                in_mbps, out_mbps,
                cpu, loss, rtt,
                neighbor_count,
            ])

    except Exception as error:
        print("   FAILED:", device["name"], "-", type(error).__name__)
        rows.append([
            timestamp, device["name"], "N/A", "unreachable",
            "", "", "", 100.0, "", 0,
        ])

    return rows


def write_rows(rows):
    new_file = not os.path.exists(CSV_FILE)
    with open(CSV_FILE, "a", newline="") as handle:
        writer = csv.writer(handle)
        if new_file:
            writer.writerow(HEADERS)
        writer.writerows(rows)


def check_alerts(device_name, rows):
    labelled_rows = [dict(zip(HEADERS, row)) for row in rows]
    alerts.process_device(device_name, labelled_rows)


try:
    next_poll = time.monotonic()
    while True:
        print("--- poll started", datetime.now().strftime("%H:%M:%S"), "---")

        with ThreadPoolExecutor(max_workers=len(DEVICES)) as executor:
            results = list(executor.map(poll_device, DEVICES))

        for device, rows in zip(DEVICES, results):
            write_rows(rows)
            print("  ", device["name"], len(rows), "rows")
            check_alerts(device["name"], rows)

        next_poll += POLL_INTERVAL
        delay = next_poll - time.monotonic()

        if delay > 0:
            print("sleeping", round(delay, 1), "seconds")
            time.sleep(delay)
        else:
            print("WARNING: poll took longer than interval, running behind")
            next_poll = time.monotonic()
except KeyboardInterrupt:
    print("\nMonitoring stopped by user.")