import re
from datetime import datetime

FMT = "%Y-%m-%d %H:%M:%S"


def read_log(path):
    entries = []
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


chaos = [e for e in read_log("chaos.log") if e[2].startswith("INJECT")]
alerts = [e for e in read_log("alerts.log") if e[1] in ("CRITICAL", "WARNING")]

results = []

for stamp, _, message in chaos:
    device = message.split("|")[1].strip().split()[0]

    match = None
    for alert_time, severity, alert_message in alerts:
        if alert_time >= stamp and device in alert_message:
            if (alert_time - stamp).total_seconds() <= 120:
                match = (alert_time, severity, alert_message)
            break

    if match:
        delay = (match[0] - stamp).total_seconds()
        results.append((stamp, message, delay, match[2]))
    else:
        results.append((stamp, message, None, "not detected"))

detected = [r for r in results if r[2] is not None]

print(f"Injected faults:  {len(results)}")
print(f"Detected:         {len(detected)}")
if detected:
    delays = [r[2] for r in detected]
    print(f"Mean detection:   {sum(delays) / len(delays):.1f}s")
    print(f"Fastest:          {min(delays):.0f}s")
    print(f"Slowest:          {max(delays):.0f}s")

print()
for stamp, message, delay, alert in results:
    shown = f"{delay:.0f}s" if delay is not None else "MISSED"
    print(f"{stamp.strftime('%H:%M:%S')}  {shown:>7}  {message[9:]}")