from pathlib import Path
import gradio as gr
import pandas as pd
import matplotlib
matplotlib.use("Agg")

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

CUSTOM_CSS = """
:root {
  --app-bg: #0b1220;
  --panel: #111c2e;
  --panel-2: #16243a;
  --line: rgba(148, 163, 184, .16);
  --muted: #94a3b8;
  --cyan: #22d3ee;
  --blue: #3b82f6;
}
.gradio-container {
  max-width: 1440px !important;
  background: var(--app-bg) !important;
  color: #e5edf7 !important;
}
body, .dark { background: var(--app-bg) !important; }
.gradio-container .main { padding-top: 18px !important; }
#hero {
  background: radial-gradient(circle at 85% 10%, rgba(34,211,238,.20), transparent 30%),
              linear-gradient(120deg, #13243c 0%, #101a2c 55%, #142c43 100%);
  border: 1px solid rgba(103,232,249,.18);
  border-radius: 22px;
  padding: 28px 30px;
  margin-bottom: 18px;
  box-shadow: 0 16px 45px rgba(0,0,0,.22);
}
#hero .eyebrow { color: #67e8f9; font-size: 11px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; }
#hero h1 { color: #f8fafc; font-size: clamp(25px, 4vw, 38px); margin: 8px 0; line-height: 1.15; }
#hero p { color: #b8c8dc; max-width: 760px; margin: 0; font-size: 14px; line-height: 1.7; }
.hero-pill {
  display:inline-block; margin-top:16px; margin-right:7px; padding:6px 11px;
  border-radius:999px; background:rgba(34,211,238,.10); color:#a5f3fc;
  border:1px solid rgba(34,211,238,.20); font-size:11px; font-weight:700;
}
.section-title { color:#f1f5f9; font-size:18px; font-weight:800; margin: 5px 0 3px; }
.section-sub { color:#94a3b8; font-size:12px; margin-bottom:14px; }
.kpi {
  background: linear-gradient(145deg, #15243a, #101b2c);
  border: 1px solid var(--line); border-radius:16px; padding:16px 18px;
  min-height:94px;
}
.kpi .label { color:#94a3b8; font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:.8px; }
.kpi .value { color:#f8fafc; font-size:25px; font-weight:800; margin-top:8px; }
.kpi .hint { color:#64748b; font-size:10px; margin-top:3px; }
.info-card {
  background:#111c2e; border:1px solid var(--line); border-radius:16px;
  padding:16px 18px; height:100%;
}
.info-card h3 { color:#e2e8f0; font-size:14px; margin:0 0 8px; }
.info-card p { color:#94a3b8; font-size:12px; line-height:1.65; margin:0; }
.step {
  background:#111c2e; border:1px solid var(--line); border-radius:14px;
  padding:13px 15px; margin:5px 0;
}
.step b { color:#e2e8f0; }
.step span { color:#94a3b8; font-size:12px; }
button.primary {
  background:linear-gradient(100deg,#0891b2,#2563eb) !important;
  border:0 !important; color:white !important; font-weight:800 !important;
}
button.primary:hover { filter:brightness(1.12); }
.tabs { border:1px solid var(--line) !important; border-radius:16px !important; padding:8px !important; background:#0e1929 !important; }
.tab-nav button { font-weight:700 !important; }
label, .wrap .label { color:#cbd5e1 !important; }
input, textarea, .input-container, .wrap[data-testid="表"] {
  border-radius:10px !important;
}
.gradio-container .block { border-color:var(--line) !important; }
.gradio-container table { font-size:12px !important; }
footer { display:none !important; }
#safety-note {
  border-left:3px solid #22d3ee; background:rgba(8,145,178,.08);
  padding:11px 14px; border-radius:8px; color:#bae6fd; font-size:12px;
}
"""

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

def _empty_metadata():
    return pd.DataFrame(columns=[
        "filename", "type", "extension", "size_mb", "resolution", "duration_seconds"
    ])

def scan_uploads(uploaded):
    paths = _paths_from_upload(uploaded)
    if not paths:
        return _empty_metadata(), "No files scanned yet. Upload files to get started.", (
            '<div class="kpi"><div class="label">Dataset status</div><div class="value">Waiting</div>'
            '<div class="hint">Upload image or video files</div></div>'
        )
    records = scan_media_files(paths)
    summary = storage_summary(records)
    df = pd.DataFrame(records)
    visible_cols = ["filename", "type", "extension", "size_mb", "resolution", "duration_seconds"]
    df = df[[c for c in visible_cols if c in df.columns]]
    message = (
        f"Scan complete — {summary['file_count']} files found. "
        f"{summary['image_count']} images · {summary['video_count']} videos · "
        f"{summary['total_size_mb']:.2f} MB total."
    )
    card = (
        '<div class="kpi"><div class="label">Dataset scanned</div>'
        f'<div class="value">{summary["file_count"]} files</div>'
        f'<div class="hint">{summary["total_size_mb"]:.2f} MB total · '
        f'{summary["image_count"]} images · {summary["video_count"]} videos</div></div>'
    )
    return df, message, card

def calculate_capacity(num_disks, disk_size, raid):
    try:
        report = capacity_report(int(num_disks), float(disk_size), raid)
        rows = [
            ["RAID level", raid],
            ["Number of disks", report["num_disks"]],
            ["Size per disk", f"{report['disk_size_gb']:.2f} GB"],
            ["Raw capacity", f"{report['raw_capacity_gb']:.2f} GB"],
            ["Usable capacity", f"{report['usable_capacity_gb']:.2f} GB"],
            ["Redundancy overhead", f"{report['overhead_gb']:.2f} GB"],
            ["Space efficiency", f"{report['efficiency_percent']:.1f}%"],
        ]
        return pd.DataFrame(rows, columns=["Metric", "Value"]), (
            f"Capacity ready: {report['usable_capacity_gb']:.2f} GB available "
            f"out of {report['raw_capacity_gb']:.2f} GB raw."
        )
    except Exception as exc:
        return pd.DataFrame(), f"Please check your settings: {exc}"

def simulate(uploaded, num_disks, disk_size, chunk_kb, raid, progress=gr.Progress()):
    global RUN_HISTORY, LAST_RUN, LAST_RAID5
    paths = _paths_from_upload(uploaded)
    if not paths:
        raise gr.Error("Please upload and scan at least one file first.")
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

        fig = comparison_chart(RUN_HISTORY)
        capfig = capacity_chart(result["capacity"])
        result_table = pd.DataFrame([{
            "Run ID": result["run_id"],
            "RAID": result["raid_level"],
            "Files": result["file_count"],
            "Data (MB)": round(result["data_size_mb"], 3),
            "Time (sec)": round(result["elapsed_seconds"], 4),
            "Throughput (MB/s)": round(result["throughput_mbps"], 3),
            "Usable (GB)": round(result["capacity"]["usable_capacity_gb"], 2),
            "Status": result["status"]
        }])
        log = "\n".join(result["log"])
        stats = summary_statistics(RUN_HISTORY)
        stat_text = "\n".join(f"{key}: {value}" for key, value in stats.items())
        status = (
            '<div class="kpi"><div class="label">Latest run</div>'
            f'<div class="value">{result["elapsed_seconds"]:.3f} sec</div>'
            f'<div class="hint">{raid} · {result["throughput_mbps"]:.2f} MB/s · Completed</div></div>'
        )
        return result_table, fig, capfig, log, stat_text, status
    except Exception as exc:
        raise gr.Error(f"Simulation could not finish: {exc}")

def recover_disk(failed_disk):
    global LAST_RAID5
    if not LAST_RAID5 or LAST_RAID5.get("raid_level") != "RAID 5":
        return "No RAID 5 run found. Run a RAID 5 simulation first."
    try:
        result = rebuild_raid5_disk(LAST_RAID5, int(failed_disk))
        state = "PASSED" if result["integrity_ok"] else "FAILED"
        return (
            f"RECOVERY {'SUCCESSFUL' if result['integrity_ok'] else 'NEEDS ATTENTION'}\n\n"
            f"Failed virtual disk: {int(failed_disk)}\n"
            f"Recovered blocks: {result['recovered_blocks']}\n"
            f"Recovery time: {result['recovery_seconds']:.4f} seconds\n"
            f"Data integrity: {state}\n\n{result['message']}"
        )
    except Exception as exc:
        return f"Recovery could not finish: {exc}"

def export_last_report():
    if RUN_HISTORY.empty or LAST_RUN is None:
        raise gr.Error("Run a simulation before creating a report.")
    return str(export_report(RUN_HISTORY, LAST_RUN, REPORTS))

with gr.Blocks(title="StorageLab | Multimedia RAID Simulator") as demo:
    gr.HTML("""
    <div id="hero">
      <div class="eyebrow">Information Storage · Interactive Lab</div>
      <h1>StorageLab</h1>
      <p>Explore how multimedia files are stored, protected and recovered.
      Compare RAID levels using a simple, guided simulation — all inside a safe virtual workspace.</p>
      <span class="hero-pill">RAID 0 · RAID 1 · RAID 5</span>
      <span class="hero-pill">Performance analytics</span>
      <span class="hero-pill">Disk recovery</span>
    </div>
    """)
    gr.HTML('<div id="safety-note">SAFE MODE · This app creates virtual disk folders inside the project workspace. It never formats, partitions or changes your physical drives.</div>')
    gr.Markdown("## Your workspace\nFollow the tabs from left to right. Start by adding files, configure your virtual disks, then run and compare simulations.")
    with gr.Tabs():
        with gr.Tab("🏠 Overview"):
            gr.Markdown('<div class="section-title">Welcome to StorageLab</div><div class="section-sub">A quick guide to what you can do here.</div>')
            with gr.Row():
                gr.HTML('<div class="info-card"><h3>01 · Analyze files</h3><p>Upload images and videos. The scanner reads file size, type, image resolution and available video metadata.</p></div>')
                gr.HTML('<div class="info-card"><h3>02 · Configure storage</h3><p>Choose how many virtual disks you want, their capacity and the RAID layout to simulate.</p></div>')
                gr.HTML('<div class="info-card"><h3>03 · Compare & recover</h3><p>Review timing and capacity charts, then test how RAID 5 rebuilds one failed virtual disk.</p></div>')
            gr.Markdown("### Which RAID should I choose?")
            with gr.Row():
                gr.HTML('<div class="info-card"><h3>RAID 0 <span style="color:#22d3ee">· Speed</span></h3><p>Splits data across disks. Full capacity, but no protection if a disk fails.</p></div>')
                gr.HTML('<div class="info-card"><h3>RAID 1 <span style="color:#22d3ee">· Copies</span></h3><p>Keeps duplicate copies on paired disks. Safer, but uses more storage.</p></div>')
                gr.HTML('<div class="info-card"><h3>RAID 5 <span style="color:#22d3ee">· Balance</span></h3><p>Uses distributed parity. Can rebuild data after one disk failure.</p></div>')
            gr.Markdown("### Recommended workflow")
            gr.HTML("""
            <div class="step"><b>1. Upload & scan</b><br><span>Select your sample photos/videos and inspect their metadata.</span></div>
            <div class="step"><b>2. Configure your disks</b><br><span>Start with 4 disks, 10 GB each, and a 1024 KB chunk size.</span></div>
            <div class="step"><b>3. Run each RAID level</b><br><span>Use the same files and settings to make comparisons meaningful.</span></div>
            <div class="step"><b>4. Try recovery & export</b><br><span>Run RAID 5, simulate one disk failure, verify recovery, then download your report.</span></div>
            """)
        with gr.Tab("📁 1 · Files"):
            gr.Markdown("## Analyze your multimedia files\nUpload multiple files, then scan them to see what the simulator will store.")
            uploads = gr.File(
                label="Choose images and videos",
                file_count="multiple", type="filepath"
            )
            with gr.Row():
                scan_btn = gr.Button("Scan files", variant="primary")
                clear_btn = gr.Button("Clear results", variant="secondary")
            scan_status = gr.Markdown("Waiting for files. Supported formats include common images and videos.")
            scan_kpi = gr.HTML('<div class="kpi"><div class="label">Dataset status</div><div class="value">Waiting</div><div class="hint">Upload image or video files</div></div>')
            metadata_table = gr.Dataframe(
                value=_empty_metadata(), label="Detected file information",
                interactive=False, wrap=True
            )
            scan_btn.click(scan_uploads, inputs=uploads, outputs=[metadata_table, scan_status, scan_kpi])
            clear_btn.click(
                lambda: (None, _empty_metadata(), "Upload cleared. Add files to start a new scan.",
                         '<div class="kpi"><div class="label">Dataset status</div><div class="value">Waiting</div><div class="hint">Upload image or video files</div></div>'),
                outputs=[uploads, metadata_table, scan_status, scan_kpi]
            )
        with gr.Tab("⚙️ 2 · Configure"):
            gr.Markdown("## Build your virtual storage\nChoose the disk layout. The capacity estimate updates when you press Calculate.")
            with gr.Row():
                with gr.Column(scale=1):
                    disks = gr.Number(label="Number of virtual disks", value=4, precision=0)
                    disk_size = gr.Number(label="Capacity per disk (GB)", value=10, precision=2)
                    chunk_size = gr.Number(label="Chunk size (KB)", value=1024, precision=0)
                    raid = gr.Radio(
                        ["RAID 0", "RAID 1", "RAID 5"],
                        value="RAID 5", label="Storage layout"
                    )
                    calc_btn = gr.Button("Calculate storage capacity", variant="primary")
                with gr.Column(scale=1):
                    capacity_status = gr.Markdown("### Capacity preview\nChoose your settings and calculate the available capacity.")
                    capacity_table = gr.Dataframe(label="Capacity breakdown", interactive=False)
            calc_btn.click(
                calculate_capacity,
                inputs=[disks, disk_size, raid],
                outputs=[capacity_table, capacity_status]
            )
            gr.Markdown("> Tip: RAID 5 needs at least 3 disks. RAID 1 in this project uses mirrored pairs.")
        with gr.Tab("🚀 3 · Simulate"):
            gr.Markdown("## Run a storage simulation\nUse the files from the Files tab and the disk settings from Configure.")
            run_btn = gr.Button("▶  Run RAID simulation", variant="primary", size="lg")
            run_status = gr.HTML('<div class="kpi"><div class="label">Simulation status</div><div class="value">Not started</div><div class="hint">Your results will appear here.</div></div>')
            run_table = gr.Dataframe(label="Latest run results", interactive=False)
            with gr.Row():
                time_plot = gr.Plot(label="Average time by RAID level")
                cap_plot = gr.Plot(label="Capacity allocation")
            with gr.Accordion("Technical details & run log", open=False):
                stats_output = gr.Textbox(label="Run history statistics", lines=5, interactive=False)
                log_output = gr.Textbox(label="Simulation log", lines=8, interactive=False)
            run_btn.click(
                simulate,
                inputs=[uploads, disks, disk_size, chunk_size, raid],
                outputs=[run_table, time_plot, cap_plot, log_output, stats_output, run_status]
            )
        with gr.Tab("🛠️ 4 · Recovery"):
            gr.Markdown("## RAID 5 disk recovery\nFirst complete a RAID 5 simulation. Then choose one virtual disk to mark as failed.")
            gr.HTML('<div class="info-card"><h3>How recovery works</h3><p>The simulator rebuilds each missing RAID 5 block by XORing the surviving blocks. It then checks the reconstructed blocks using SHA-256 hashes.</p></div>')
            with gr.Row():
                failed_disk = gr.Number(label="Failed disk ID (starts at 0)", value=0, precision=0)
                recover_btn = gr.Button("Simulate failure & rebuild", variant="primary")
            recovery_output = gr.Textbox(label="Recovery report", lines=9, interactive=False,
                                         placeholder="Your recovery result will appear here.")
            recover_btn.click(recover_disk, inputs=failed_disk, outputs=recovery_output)
        with gr.Tab("📊 5 · Export"):
            gr.Markdown("## Take your results with you\nCreate a ZIP report with the run history, configuration and charts.")
            gr.HTML('<div class="info-card"><h3>Included in the report</h3><p>CSV run history · Text summary · JSON configuration · Performance chart · Capacity chart</p></div>')
            export_btn = gr.Button("Create downloadable report", variant="primary")
            download = gr.File(label="Your report bundle")
            export_btn.click(export_last_report, outputs=download)

    gr.Markdown(
        "<center><span style='color:#64748b;font-size:11px'>STORAGELAB · Multimedia Storage Performance Simulator · Educational software simulation</span></center>"
    )

if __name__ == "__main__":
    demo.queue().launch(
        theme=gr.themes.Soft(primary_hue="cyan", secondary_hue="blue", neutral_hue="slate"),
        css=CUSTOM_CSS
    )
