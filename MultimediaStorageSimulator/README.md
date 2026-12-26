# Multimedia Storage Performance Simulator

A Python + Gradio educational application that scans image/video files, estimates RAID capacity, simulates RAID 0/1/5 layouts on virtual disk folders, measures file-operation time, visualizes results, and demonstrates RAID 5 disk rebuild using XOR parity.

## Safety
This is a software simulation. It creates folders and chunk files only inside this project’s `workspace/` directory. It does not format, partition, or modify physical disks. Use sample files first and keep backups of important data.

## Requirements
- Python 3.9 or newer recommended
- pip
- Optional: FFmpeg/ffprobe for video duration and stream metadata

## Setup
```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
python app.py
```
Open the local URL printed by Gradio in your browser.

## How to use
1. Open **Upload & Metadata** and select multiple image/video files.
2. Click **Scan files** to inspect names, sizes, types and available metadata.
3. In **RAID Configuration**, choose disk count, disk size, chunk size and RAID level.
4. Click **Calculate capacity** to see raw/usable capacity and redundancy overhead.
5. Open **Run Simulation** and click **Run RAID simulation**.
6. Compare the result table and charts.
7. After a RAID 5 run, open **RAID 5 Failure & Recovery**, choose a zero-based disk ID, and run the rebuild.
8. Use **Export** to create a ZIP containing CSV, summary, JSON configuration and chart images.

## RAID models used
- RAID 0: round-robin chunk striping; no redundancy.
- RAID 1: whole-file mirroring across disk pairs. An odd final disk is unused in the paired model.
- RAID 5: data chunks are grouped into stripes, parity is XOR of the stripe's data blocks, and parity position rotates by stripe.

## Important interpretation
Elapsed time measures the program's file operations on the current computer. Results depend on filesystem caching, CPU, memory, storage device and background load. They are not a controlled benchmark of physical RAID hardware. The application is intended for learning and demonstration.

## Current limitations
- The Gradio upload control accepts multiple files. Directory upload can be added depending on the Gradio version/deployment.
- Video metadata beyond basic file information requires `ffprobe`.
- RAID 1 is a simplified mirrored-pair model.
- The rebuild demonstration reconstructs RAID 5 virtual disk blocks; it is not a production RAID controller.
- The application keeps the most recent run and run history in memory for the current process.

## Project structure
```text
MultimediaStorageSimulator/
  app.py
  modules/
    metadata_reader.py
    raid_calculations.py
    raid_simulation.py
    recovery.py
    data_analysis.py
    visualization.py
    report_export.py
  workspace/
  reports/
  requirements.txt
  README.md
  docs/
    Project_Implementation_Guide.pdf
```
