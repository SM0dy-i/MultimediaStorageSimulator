from pathlib import Path
import gradio as gr
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from modules.metadata_reader import scan_media_files
from modules.raid_calculations import storage_summary, capacity_report
from modules.raid_simulation import run_raid_simulation
from modules.recovery import rebuild_raid5_disk
from modules.data_analysis import append_run, summary_statistics
from modules.visualization import comparison_chart, capacity_chart
from modules.report_export import export_report

APP_ROOT = Path(__file__).resolve().parent
WORKSPACE = APP_ROOT / "workspace"
REPORTS = APP_ROOT / "reports"
WORKSPACE.mkdir(exist_ok=True)
REPORTS.mkdir(exist_ok=True)

RUN_HISTORY = pd.DataFrame()
LAST_RUN = None
LAST_RAID5 = None

def _paths_from_upload(uploaded):
    if uploaded is None:
        return []
    if not isinstance(uploaded, list):
        uploaded = [uploaded]
    result = []
    for item in uploaded:
        if item is None:
            continue
        value = getattr(item, "name", item)
        p = Path(str(value))
        if p.is_file():
            result.append(p)
    return result

def scan_uploads(uploaded):
    paths = _paths_from_upload(uploaded)
    if not paths:
        return pd.DataFrame(), "Upload one or more image/video files first.", "0 files"
    records = scan_media_files(paths)
    df = pd.DataFrame(records)
    summary = storage_summary(records)
    message = (
        f"Scanned {summary['file_count']} files | "
        f"Images: {summary['image_count']} | Videos: {summary['video_count']} | "
        f"Total: {summary['total_size_mb']:.2f} MB"
    )
    return df, message, f"{summary['file_count']} files • {summary['total_size_mb']:.2f} MB"

def calculate_capacity(num_disks, disk_size, raid):
    try:
        report = capacity_report(int(num_disks), float(disk_size), raid)
        rows = [
            ["RAID level", raid],
            ["Number of disks", report["num_disks"]],
            ["Disk size", f"{report['disk_size_gb']:.2f} GB"],
            ["Raw capacity", f"{report['raw_capacity_gb']:.2f} GB"],
            ["Usable capacity", f"{report['usable_capacity_gb']:.2f} GB"],
            ["Redundancy / overhead", f"{report['overhead_gb']:.2f} GB"],
            ["Space efficiency", f"{report['efficiency_percent']:.1f}%"],
        ]
        return pd.DataFrame(rows, columns=["Metric", "Value"]), "Capacity calculation complete."
    except Exception as exc:
        return pd.DataFrame(), f"Input error: {exc}"

def simulate(uploaded, num_disks, disk_size, chunk_kb, raid, progress=gr.Progress()):
    global RUN_HISTORY, LAST_RUN, LAST_RAID5
    paths = _paths_from_upload(uploaded)
    if not paths:
        raise gr.Error("Upload at least one image or video file.")
    try:
        num_disks = int(num_disks)
        disk_size = float(disk_size)
        chunk_kb = int(chunk_kb)
        result = run_raid_simulation(
            paths=paths, raid_level=raid, num_disks=num_disks,
            disk_size_gb=disk_size, chunk_size_kb=chunk_kb,
            workspace=WORKSPACE, progress=progress
        )
        LAST_RUN = result
        if raid == "RAID 5":
            LAST_RAID5 = result
        RUN_HISTORY = append_run(RUN_HISTORY, result)
        comparison = RUN_HISTORY.copy()
        stats = summary_statistics(RUN_HISTORY)
        fig = comparison_chart(comparison)
        capfig = capacity_chart(result["capacity"])
        result_table = pd.DataFrame([{
            "Run ID": result["run_id"],
            "RAID": result["raid_level"],
            "Files": result["file_count"],
            "Data (MB)": round(result["data_size_mb"], 3),
            "Elapsed (s)": round(result["elapsed_seconds"], 4),
            "Throughput (MB/s)": round(result["throughput_mbps"], 3),
            "Usable (GB)": round(result["capacity"]["usable_capacity_gb"], 2),
            "Status": result["status"]
        }])
        log = "\n".join(result["log"])
        stat_text = "\n".join(f"{k}: {v}" for k, v in stats.items())
        return result_table, fig, capfig, log, stat_text, "Simulation finished successfully."
    except Exception as exc:
        raise gr.Error(f"Simulation failed: {exc}")

def recover_disk(failed_disk):
    global LAST_RAID5
    if not LAST_RAID5 or LAST_RAID5.get("raid_level") != "RAID 5":
        return "Run a RAID 5 simulation first."
    try:
        result = rebuild_raid5_disk(LAST_RAID5, int(failed_disk))
        return (
            f"Recovery completed.\nFailed disk: {failed_disk}\n"
            f"Recovered blocks: {result['recovered_blocks']}\n"
            f"Recovery time: {result['recovery_seconds']:.4f} seconds\n"
            f"Integrity check: {'PASSED' if result['integrity_ok'] else 'FAILED'}\n"
            f"Details: {result['message']}"
        )
    except Exception as exc:
        return f"Recovery failed: {exc}"

def export_last_report():
    if RUN_HISTORY.empty:
        raise gr.Error("Run at least one simulation before exporting.")
    zip_path = export_report(RUN_HISTORY, LAST_RUN, REPORTS)
    return str(zip_path)

with gr.Blocks(title="Multimedia Storage Performance Simulator", theme=gr.themes.Soft()) as demo:
    gr.Markdown(
        "# Multimedia Storage Performance Simulator\n"
        "Analyze image/video files, simulate RAID storage on virtual disks, compare capacity and timing, "
        "and demonstrate RAID 5 recovery."
    )
    gr.Markdown(
        "**Safety:** this application creates virtual disk folders inside its own `workspace/` directory. "
        "It does not format, partition, or modify physical disks."
    )
    with gr.Tab("1. Upload & Metadata"):
        uploads = gr.File(
            label="Choose image/video files (you can select multiple files)",
            file_count="multiple", type="filepath"
        )
        scan_btn = gr.Button("Scan files", variant="primary")
        scan_status = gr.Markdown()
        scan_summary = gr.Textbox(label="Dataset summary", interactive=False)
        metadata_table = gr.Dataframe(label="File metadata", interactive=False, wrap=True)
        scan_btn.click(scan_uploads, inputs=uploads, outputs=[metadata_table, scan_status, scan_summary])

    with gr.Tab("2. RAID Configuration"):
        with gr.Row():
            disks = gr.Number(label="Number of virtual disks", value=4, precision=0)
            disk_size = gr.Number(label="Disk size (GB)", value=10, precision=2)
            chunk_size = gr.Number(label="Chunk / strip size (KB)", value=1024, precision=0)
        raid = gr.Radio(["RAID 0", "RAID 1", "RAID 5"], value="RAID 5", label="RAID level")
        calc_btn = gr.Button("Calculate capacity")
        capacity_table = gr.Dataframe(label="Capacity calculation", interactive=False)
        capacity_status = gr.Markdown()
        calc_btn.click(calculate_capacity, inputs=[disks, disk_size, raid], outputs=[capacity_table, capacity_status])

    with gr.Tab("3. Run Simulation"):
        run_btn = gr.Button("Run RAID simulation", variant="primary")
        run_status = gr.Markdown()
        run_table = gr.Dataframe(label="Latest simulation result", interactive=False)
        log_output = gr.Textbox(label="Simulation log", lines=10, interactive=False)
        stats_output = gr.Textbox(label="Run-history summary statistics", lines=5, interactive=False)
        with gr.Row():
            time_plot = gr.Plot(label="Elapsed time comparison")
            cap_plot = gr.Plot(label="Capacity breakdown")
        run_btn.click(
            simulate,
            inputs=[uploads, disks, disk_size, chunk_size, raid],
            outputs=[run_table, time_plot, cap_plot, log_output, stats_output, run_status]
        )

    with gr.Tab("4. RAID 5 Failure & Recovery"):
        gr.Markdown(
            "This demonstration is available after a successful RAID 5 run. "
            "It reconstructs the failed virtual disk's blocks from the surviving blocks and XOR parity."
        )
        failed_disk = gr.Number(label="Virtual disk ID to fail (zero-based)", value=0, precision=0)
        recover_btn = gr.Button("Simulate disk failure and rebuild", variant="primary")
        recovery_output = gr.Textbox(label="Recovery result", lines=8, interactive=False)
        recover_btn.click(recover_disk, inputs=failed_disk, outputs=recovery_output)

    with gr.Tab("5. Export"):
        gr.Markdown("Export the run history, latest run summary, configuration, and charts as a ZIP archive.")
        export_btn = gr.Button("Create report ZIP", variant="primary")
        download = gr.File(label="Download report bundle")
        export_btn.click(export_last_report, outputs=download)

    gr.Markdown("---\n**Project note:** timings are software file-operation measurements on the current computer, not a hardware RAID benchmark.")

if __name__ == "__main__":
    demo.queue().launch()
