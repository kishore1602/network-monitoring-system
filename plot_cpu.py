import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

MAX_GAP = pd.Timedelta(minutes=2)
START = "2026-08-17 14:15"
END = "2026-08-17 15:20"

df = pd.read_csv("network_status.csv", parse_dates=["timestamp"])
df = df[(df["timestamp"] >= START) & (df["timestamp"] <= END)]

cpu = df[["timestamp", "device", "cpu_percent"]].dropna()
cpu = cpu.drop_duplicates(subset=["timestamp", "device"])


def break_gaps(data):
    data = data.sort_values("timestamp").reset_index(drop=True)
    gaps = data["timestamp"].diff() > MAX_GAP
    data.loc[gaps, "cpu_percent"] = np.nan
    return data


fig, ax = plt.subplots(figsize=(14, 5))

for device in sorted(cpu["device"].unique()):
    data = break_gaps(cpu[cpu["device"] == device])
    ax.plot(data["timestamp"], data["cpu_percent"], label=device, linewidth=1.2)

ax.axhline(80, color="red", linestyle="--", linewidth=1, label="Alert threshold (80%)")

ax.set_title("CPU utilisation per router - 60 minute chaos run")
ax.set_xlabel("Time")
ax.set_ylabel("CPU %")
ax.set_ylim(0, 105)
ax.legend()
ax.grid(alpha=0.3)

fig.autofmt_xdate()
fig.tight_layout()
fig.savefig("cpu_usage_session.png", dpi=120)

print("Saved cpu_usage_session.png")