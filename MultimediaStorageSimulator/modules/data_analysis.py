import pandas as pd

COLUMNS = [
    "RunID", "RAID", "NumDisks", "ChunkSizeKB", "FileCount",
    "DataSizeMB", "TotalTime_s", "Throughput_MBps", "UsableCapacity_GB",
    "RedundancyOverhead_GB"
]

def append_run(df, result):
    row = {
        "RunID": result["run_id"],
        "RAID": result["raid_level"],
        "NumDisks": result["num_disks"],
        "ChunkSizeKB": result["chunk_size_kb"],
        "FileCount": result["file_count"],
        "DataSizeMB": result["data_size_mb"],
        "TotalTime_s": result["elapsed_seconds"],
        "Throughput_MBps": result["throughput_mbps"],
        "UsableCapacity_GB": result["capacity"]["usable_capacity_gb"],
        "RedundancyOverhead_GB": result["capacity"]["overhead_gb"]
    }
    if df is None or df.empty:
        return pd.DataFrame([row], columns=COLUMNS)
    return pd.concat([df, pd.DataFrame([row])], ignore_index=True)

def summary_statistics(df):
    if df is None or df.empty:
        return {"message": "No simulation runs yet."}
    output = {}
    for col in ["TotalTime_s", "Throughput_MBps", "DataSizeMB"]:
        output[f"{col} mean"] = round(float(df[col].mean()), 4)
        output[f"{col} min"] = round(float(df[col].min()), 4)
        output[f"{col} max"] = round(float(df[col].max()), 4)
    return output
