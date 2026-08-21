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

loss = df[["timestamp", "device", "packet_loss_pct"]].dropna()
loss = loss.drop_duplicates(subset=["timestamp", "device"])


def break_gaps(data):
    data = data.sort_values("timestamp").reset_index(drop=True)
    gaps = data["timestamp"].diff() > MAX_GAP
    data.loc[gaps, "packet_loss_pct"] = np.nan
    return data


fig, ax = plt.subplots(figsize=(14, 5))

for device in sorted(loss["device"].unique()):
    data = break_gaps(loss[loss["device"] == device])
    ax.plot(data["timestamp"], data["packet_loss_pct"],
            label=device, linewidth=1.2, marker="o", markersize=3)

ax.axhline(5, color="red", linestyle="--", linewidth=1, label="Alert threshold (5%)")

ax.set_title("Packet loss per router - 60 minute chaos run")
ax.set_xlabel("Time")
ax.set_ylabel("Packet loss %")
ax.set_ylim(-5, 105)
ax.legend()
ax.grid(alpha=0.3)

fig.autofmt_xdate()
fig.tight_layout()
fig.savefig("packet_loss_session.png", dpi=120)

print("Saved packet_loss_session.png")