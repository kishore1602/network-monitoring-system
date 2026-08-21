import logging

CPU_THRESHOLD = 80.0
LOSS_THRESHOLD = 5.0

# Interfaces report as 1G, but a software-forwarded vEOS lab cannot
# approach that. Capacity is declared here so utilisation is a real
# percentage; the value is lab-scaled, not the physical link speed.
LINK_CAPACITY_MBPS = 8.0
UTILISATION_THRESHOLD = 70.0

logger = logging.getLogger("netmonitor")
logger.setLevel(logging.INFO)
logger.propagate = False

if not logger.handlers:
    handler = logging.FileHandler("alerts.log")
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    logger.addHandler(handler)

ACTIVE = {}


def utilisation(value):
    if value in (None, ""):
        return None
    try:
        return round(100.0 * float(value) / LINK_CAPACITY_MBPS, 1)
    except ValueError:
        return None


def check_interface(row):
    found = {}
    device = row["device"]
    interface = row["interface"]

    if row["status"] != "connected":
        found[f"{device}|{interface}|down"] = (
            "CRITICAL",
            f"{device} {interface} is down (status: {row['status']})",
            f"{device} {interface} recovered",
        )
        return found

    in_util = utilisation(row.get("in_mbps"))
    out_util = utilisation(row.get("out_mbps"))
    peak = max([u for u in (in_util, out_util) if u is not None], default=None)

    if peak is not None and peak > UTILISATION_THRESHOLD:
        found[f"{device}|{interface}|bw"] = (
            "WARNING",
            f"{device} {interface} bandwidth at {peak}% of "
            f"{LINK_CAPACITY_MBPS} Mbps (threshold {UTILISATION_THRESHOLD}%)",
            f"{device} {interface} bandwidth back to normal",
        )

    return found


def check_device(row):
    found = {}
    device = row["device"]

    cpu = row.get("cpu_percent")
    if cpu not in (None, "") and float(cpu) > CPU_THRESHOLD:
        found[f"{device}|cpu"] = (
            "WARNING",
            f"{device} CPU at {cpu}% (threshold {CPU_THRESHOLD}%)",
            f"{device} CPU back to normal",
        )

    loss = row.get("packet_loss_pct")
    if loss not in (None, "") and float(loss) > LOSS_THRESHOLD:
        found[f"{device}|loss"] = (
            "WARNING",
            f"{device} packet loss at {loss}% (threshold {LOSS_THRESHOLD}%)",
            f"{device} packet loss back to normal",
        )

    return found


def process_device(device, rows):
    previous = ACTIVE.get(device, {})
    current = {}

    unreachable = any(row["status"] == "unreachable" for row in rows)

    if unreachable:
        current[f"{device}|unreachable"] = (
            "CRITICAL",
            f"{device} is unreachable",
            f"{device} is reachable again",
        )
        for key, value in previous.items():
            if not key.endswith("|unreachable"):
                current[key] = value
    else:
        for row in rows:
            current.update(check_interface(row))
        if rows:
            current.update(check_device(rows[0]))

    for key, (severity, message, _) in current.items():
        if key not in previous:
            if severity == "CRITICAL":
                logger.critical(message)
            else:
                logger.warning(message)
            print(f"   [{severity}] {message}")

    current_row = rows[0] if rows else {}

    for key, (_, _, recovery) in previous.items():
        if key not in current:
            if key.endswith("|cpu"):
                recovery = f"{device} CPU back to normal ({current_row.get('cpu_percent', '?')}%)"
            elif key.endswith("|loss"):
                recovery = f"{device} packet loss back to normal ({current_row.get('packet_loss_pct', '?')}%)"
            logger.info(recovery)
            print(f"   [RESOLVED] {recovery}")

    ACTIVE[device] = current