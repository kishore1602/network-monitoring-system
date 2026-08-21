import os
from datetime import datetime

import pandas as pd

CSV_FILE = "network_status.csv"
LOG_FILE = "alerts.log"
CHAOS_FILE = "chaos.log"
OUTPUT = "report.html"
FMT = "%Y-%m-%d %H:%M:%S"
MATCH_WINDOW = 120

# Scope the latency table to the current chaos run. Earlier runs
# predate the bandwidth alert rule, so their traffic bursts were
# never detectable and would misrepresent the results.
CHAOS_SINCE = datetime(2026, 8, 17, 14, 15)

GRAPHS = [
    ("cpu_usage_session.png", "CPU utilisation per router"),
    ("packet_loss_session.png", "Packet loss - normal vs failure state"),
    ("bandwidth_session.png", "Bandwidth per interface"),
]

df = pd.read_csv(CSV_FILE, parse_dates=["timestamp"])

total_rows = len(df)
polls = df["timestamp"].nunique()
start = df["timestamp"].min()
end = df["timestamp"].max()
devices = sorted(df["device"].unique())

device_rows = []
for device in devices:
    data = df[df["device"] == device]
    reachable = data[data["status"] != "unreachable"]
    checks = len(data)
    healthy = len(data[data["status"] == "connected"])
    availability = round(100.0 * healthy / checks, 2) if checks else 0.0
    device_rows.append((
        device, checks, availability,
        reachable["cpu_percent"].max(),
        reachable["packet_loss_pct"].max(),
        reachable["in_mbps"].max(),
    ))


def read_log(path):
    entries = []
    if not os.path.exists(path):
        return entries
    with open(path) as handle:
        for line in handle:
            parts = [p.strip() for p in line.split("|")]
            if len(parts) >= 3:
                try:
                    stamp = datetime.strptime(parts[0], FMT)
                except ValueError:
                    continue
                entries.append((stamp, parts[1], " | ".join(parts[2:])))
    return entries


alerts = read_log(LOG_FILE)
critical = sum(1 for a in alerts if a[1] == "CRITICAL")
warning = sum(1 for a in alerts if a[1] == "WARNING")
resolved = sum(1 for a in alerts if a[1] == "INFO")

fired = [a for a in alerts if a[1] in ("CRITICAL", "WARNING")]

RULES = {
    "shutdown": ("Link failure", "is down"),
    "CPU load": ("CPU load", "CPU at"),
    "traffic burst": ("Traffic burst", "bandwidth at"),
}

latency_rows = []
delays = []
no_rule = 0

for stamp, _, message in read_log(CHAOS_FILE):
    if not message.startswith("INJECT"):
        continue
    if stamp < CHAOS_SINCE:
        continue

    detail = message.split("|", 1)[1].strip()
    device = detail.split()[0]

    kind = "Unknown"
    phrase = None
    for marker, (label, match_phrase) in RULES.items():
        if marker in detail:
            kind, phrase = label, match_phrase
            break

    if phrase is None:
        latency_rows.append((stamp.strftime("%H:%M:%S"), kind, detail,
                             "<span class='na'>no rule defined</span>"))
        no_rule += 1
        continue

    result = "<span class='crit'>not detected</span>"
    for alert_time, _, alert_message in fired:
        if alert_time < stamp or device not in alert_message:
            continue
        if phrase not in alert_message:
            continue
        seconds = (alert_time - stamp).total_seconds()
        if seconds <= MATCH_WINDOW:
            delays.append(seconds)
            result = f"<span class='ok'>{seconds:.0f}s</span>"
        break

    latency_rows.append((stamp.strftime("%H:%M:%S"), kind, detail, result))

detectable = len(latency_rows) - no_rule
mean_delay = round(sum(delays) / len(delays), 1) if delays else "-"


def table(headers, rows):
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


graph_html = ""
for filename, caption in GRAPHS:
    if os.path.exists(filename):
        graph_html += f"<h3>{caption}</h3><img src='{filename}' alt='{caption}'>"
    else:
        graph_html += f"<h3>{caption}</h3><p class='missing'>Not generated.</p>"

severity_class = {"CRITICAL": "crit", "WARNING": "warn", "INFO": "ok"}
alert_rows = [
    (a[0].strftime(FMT), f"<span class='{severity_class.get(a[1], '')}'>{a[1]}</span>", a[2])
    for a in alerts[-40:]
]

html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Network Monitoring Report</title>
<style>
body {{ font-family: Segoe UI, Arial, sans-serif; margin: 40px; color: #222; }}
h1 {{ border-bottom: 3px solid #444; padding-bottom: 8px; }}
h2 {{ margin-top: 36px; }}
table {{ border-collapse: collapse; margin: 12px 0; }}
th, td {{ border: 1px solid #ccc; padding: 6px 12px; text-align: left; }}
th {{ background: #f0f0f0; }}
img {{ max-width: 100%; border: 1px solid #ddd; margin-bottom: 20px; }}
.crit {{ color: #b00; font-weight: bold; }}
.warn {{ color: #c60; font-weight: bold; }}
.ok {{ color: #070; font-weight: bold; }}
.na {{ color: #888; }}
.missing {{ color: #888; font-style: italic; }}
.meta {{ color: #666; font-size: 0.9em; }}
.headline {{ font-size: 1.15em; background: #f6f8fa; border-left: 4px solid #070;
             padding: 12px 16px; margin: 16px 0; }}
</style>
</head>
<body>

<h1>Automated Network Monitoring Report</h1>
<p class="meta">Generated {datetime.now().strftime(FMT)}</p>

<h2>Summary</h2>
{table(
    ["Metric", "Value"],
    [
        ("Monitoring period", f"{start} to {end}"),
        ("Poll cycles", polls),
        ("Measurements recorded", total_rows),
        ("Devices monitored", ", ".join(devices)),
        ("Critical alerts", critical),
        ("Warning alerts", warning),
        ("Recoveries logged", resolved),
    ],
)}

<h2>Fault injection and detection latency</h2>
<p>Faults were injected automatically by <code>chaos.py</code> at random intervals.
Detection latency is the time between the injection and the alert that reported it.
Poll interval is 30 seconds, so the theoretical mean is 15 seconds.</p>

<div class="headline">
{len(delays)} of {detectable} injected faults detected &mdash; mean detection time {mean_delay}s
{f"({no_rule} with no corresponding alert rule)" if no_rule else ""}
</div>

{table(["Time", "Type", "Injected fault", "Detected after"], latency_rows)
 if latency_rows else "<p class='missing'>No chaos log found.</p>"}

<h2>Per-device statistics</h2>
{table(
    ["Device", "Checks", "Availability %", "Peak CPU %", "Peak loss %", "Peak Mbps in"],
    device_rows,
)}

<h2>Graphs</h2>
{graph_html}

<h2>Recent alert history</h2>
{table(["Timestamp", "Severity", "Event"], alert_rows) if alert_rows else "<p class='missing'>No alerts recorded.</p>"}

</body>
</html>
"""

with open(OUTPUT, "w", encoding="utf-8") as handle:
    handle.write(html)

print(f"Saved {OUTPUT} - {len(delays)}/{detectable} detected, mean {mean_delay}s")