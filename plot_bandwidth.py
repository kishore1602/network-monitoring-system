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

bw = df[["timestamp", "device", "interface", "in_mbps", "out_mbps"]].dropna()


def break_gaps(data, column):
    data = data.sort_values("timestamp").reset_index(drop=True)
    gaps = data["timestamp"].diff() > MAX_GAP
    data.loc[gaps, column] = np.nan
    return data


devices = sorted(bw["device"].unique())
fig, axes = plt.subplots(2, 2, figsize=(14, 8), sharex=True, sharey=True)

for ax, device in zip(axes.flat, devices):
    device_data = bw[bw["device"] == device]

    for interface in sorted(device_data["interface"].unique()):
        data = break_gaps(device_data[device_data["interface"] == interface], "in_mbps")
        ax.plot(data["timestamp"], data["in_mbps"], label=f"{interface} in", linewidth=1.2)

    ax.set_title(device)
    ax.set_ylabel("Mbps in")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)

fig.suptitle("Inbound bandwidth per interface - 60 minute chaos run")
fig.autofmt_xdate()
fig.tight_layout()
fig.savefig("bandwidth_session.png", dpi=120)

print("Saved bandwidth_session.png")