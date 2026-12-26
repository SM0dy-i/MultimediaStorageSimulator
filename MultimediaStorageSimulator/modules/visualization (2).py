from matplotlib.figure import Figure

def comparison_chart(df):
    fig = Figure(figsize=(7, 4))
    ax = fig.add_subplot(111)
    if df is None or df.empty:
        ax.text(0.5, 0.5, "No simulation data", ha="center", va="center")
    else:
        grouped = df.groupby("RAID", as_index=False)["TotalTime_s"].mean()
        ax.bar(grouped["RAID"], grouped["TotalTime_s"])
        ax.set_ylabel("Elapsed time (seconds)")
        ax.set_title("Average simulation time by RAID level")
        ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    return fig

def capacity_chart(capacity):
    fig = Figure(figsize=(5, 4))
    ax = fig.add_subplot(111)
    usable = capacity["usable_capacity_gb"]
    overhead = capacity["overhead_gb"]
    ax.pie(
        [usable, overhead],
        labels=["Usable data", "Redundancy / overhead"],
        autopct="%1.1f%%", startangle=90
    )
    ax.set_title("Raw capacity allocation")
    fig.tight_layout()
    return fig
