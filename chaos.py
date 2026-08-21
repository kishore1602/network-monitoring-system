import logging
import os
import random
import time
from datetime import datetime

from dotenv import load_dotenv
from netmiko import ConnectHandler

load_dotenv()

USERNAME = os.getenv("NET_USERNAME")
PASSWORD = os.getenv("NET_PASSWORD")

DEVICES = {
    "CORE1": "192.168.109.11",
    "CORE2": "192.168.109.12",
    "DIST1": "192.168.109.13",
    "DIST2": "192.168.109.14",
}

# Only redundant data links. Management1 is NEVER touched.
LINKS = [
    ("CORE1", "Ethernet1"), ("CORE1", "Ethernet2"), ("CORE1", "Ethernet3"),
    ("CORE2", "Ethernet1"), ("CORE2", "Ethernet2"), ("CORE2", "Ethernet3"),
    ("DIST1", "Ethernet1"), ("DIST1", "Ethernet2"),
    ("DIST2", "Ethernet1"), ("DIST2", "Ethernet2"),
]

RUN_MINUTES = 60
FAULT_SECONDS = (60, 100)
GAP_SECONDS = (60, 150)

logger = logging.getLogger("chaos")
logger.setLevel(logging.INFO)
logger.propagate = False

if not logger.handlers:
    handler = logging.FileHandler("chaos.log")
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)s | %(message)s",
                          datefmt="%Y-%m-%d %H:%M:%S")
    )
    logger.addHandler(handler)


def connect(device):
    return ConnectHandler(
        device_type="arista_eos",
        host=DEVICES[device],
        username=USERNAME,
        password=PASSWORD,
        conn_timeout=10,
        banner_timeout=10,
        auth_timeout=10,
    )


def event(kind, message):
    logger.info(f"{kind} | {message}")
    print(f"   [{kind}] {message}")


def link_fault():
    device, interface = random.choice(LINKS)
    duration = random.randint(*FAULT_SECONDS)
    connection = connect(device)

    try:
        connection.send_config_set([f"interface {interface}", "shutdown"], read_timeout=20)
        event("INJECT", f"{device} {interface} shutdown ({duration}s)")
        time.sleep(duration)
    finally:
        try:
            connection.send_config_set(
                [f"interface {interface}", "no shutdown"], read_timeout=20
            )
            event("RESTORE", f"{device} {interface} no shutdown")
        except Exception as error:
            event("ERROR", f"RESTORE FAILED {device} {interface} - {type(error).__name__}")
        connection.disconnect()


def cpu_fault():
    device = random.choice(list(DEVICES))
    duration = random.randint(*FAULT_SECONDS)
    connection = connect(device)

    try:
        event("INJECT", f"{device} CPU load ({duration}s)")
        command = (
            f"bash timeout {duration + 10} sh -c "
            f"'timeout {duration} sh -c \"while :; do :; done\" & "
            f"timeout {duration} sh -c \"while :; do :; done\" & wait'"
        )
        connection.send_command(command, read_timeout=duration + 40)
        event("RESTORE", f"{device} CPU load ended")
    finally:
        connection.disconnect()


def traffic_fault():
    duration = random.randint(*FAULT_SECONDS)
    connection = connect("DIST2")

    try:
        event("INJECT", f"DIST2 traffic burst to 1.1.1.1 ({duration}s)")
        connection.send_command(
            f"bash sudo ping -f -s 1400 -w {duration} 1.1.1.1",
            read_timeout=duration + 40,
        )
        event("RESTORE", "DIST2 traffic burst ended")
    finally:
        connection.disconnect()


FAULTS = [link_fault, link_fault, cpu_fault, traffic_fault]

if not USERNAME or not PASSWORD:
    raise SystemExit("Missing NET_USERNAME or NET_PASSWORD - check your .env file")

end_time = time.monotonic() + RUN_MINUTES * 60
count = 0

event("START", f"chaos run started, {RUN_MINUTES} minutes")

try:
    while time.monotonic() < end_time:
        fault = random.choice(FAULTS)
        count += 1
        print(f"--- fault {count} at {datetime.now().strftime('%H:%M:%S')} ---")

        try:
            fault()
        except Exception as error:
            event("ERROR", f"{fault.__name__} failed: {type(error).__name__}")

        gap = random.randint(*GAP_SECONDS)
        print(f"   waiting {gap}s")
        time.sleep(gap)

except KeyboardInterrupt:
    print("\nStopped by user.")
finally:
    event("END", f"chaos run finished, {count} faults injected")