from pathlib import Path
import json
import zipfile
import pandas as pd
import matplotlib
matplotlib.use("Agg")
from modules.visualization import comparison_chart, capacity_chart

def export_report(history, last_run, reports_dir):
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_dir = reports_dir / f"report_{last_run['run_id']}"
    report_dir.mkdir(parents=True, exist_ok=True)

    history.to_csv(report_dir / "RAID_Report.csv", index=False)
    summary = [
        "Multimedia Storage Performance Simulator",
        f"Last run: {last_run['run_id']}",
        f"RAID: {last_run['raid_level']}",
        f"Files: {last_run['file_count']}",
        f"Data size: {last_run['data_size_mb']:.4f} MB",
        f"Elapsed time: {last_run['elapsed_seconds']:.6f} seconds",
        f"Throughput: {last_run['throughput_mbps']:.4f} MB/s",
        f"Usable capacity: {last_run['capacity']['usable_capacity_gb']:.4f} GB",
        f"Redundancy overhead: {last_run['capacity']['overhead_gb']:.4f} GB",
        "",
        "Timing is measured for software file operations in this environment; it is not a physical RAID benchmark."
    ]
    (report_dir / "Summary.txt").write_text("\n".join(summary), encoding="utf-8")
    config = {
        "raid_level": last_run["raid_level"],
        "num_disks": last_run["num_disks"],
        "disk_size_gb": last_run["disk_size_gb"],
        "chunk_size_kb": last_run["chunk_size_kb"]
    }
    (report_dir / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")

    fig = comparison_chart(history)
    fig.savefig(report_dir / "plot_1_raid_time.png", dpi=150)
    import matplotlib.pyplot as plt
    plt.close(fig)
    capfig = capacity_chart(last_run["capacity"])
    capfig.savefig(report_dir / "plot_2_capacity.png", dpi=150)
    plt.close(capfig)

    zip_path = reports_dir / f"MultimediaStorage_Report_{last_run['run_id']}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in report_dir.iterdir():
            zf.write(item, arcname=item.name)
    return zip_path
