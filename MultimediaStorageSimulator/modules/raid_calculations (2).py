import math

def storage_summary(records):
    total = sum(int(r["size_bytes"]) for r in records)
    return {
        "file_count": len(records),
        "image_count": sum(r["type"] == "Image" for r in records),
        "video_count": sum(r["type"] == "Video" for r in records),
        "other_count": sum(r["type"] == "Other" for r in records),
        "total_size_bytes": total,
        "total_size_mb": total / (1024 ** 2),
        "total_size_gb": total / (1024 ** 3),
    }

def capacity_report(num_disks, disk_size_gb, raid_level):
    n = int(num_disks)
    size = float(disk_size_gb)
    if n < 2:
        raise ValueError("At least 2 disks are required.")
    if not math.isfinite(size) or size <= 0:
        raise ValueError("Disk size must be a finite number greater than zero.")
    raw = n * size
    if raid_level == "RAID 0":
        usable = raw
    elif raid_level == "RAID 1":
        usable = (n // 2) * size
    elif raid_level == "RAID 5":
        if n < 3:
            raise ValueError("RAID 5 requires at least 3 disks.")
        usable = (n - 1) * size
    else:
        raise ValueError("Unsupported RAID level.")
    overhead = raw - usable
    return {
        "num_disks": n, "disk_size_gb": size,
        "raw_capacity_gb": raw, "usable_capacity_gb": usable,
        "overhead_gb": overhead,
        "efficiency_percent": (usable / raw * 100) if raw else 0
    }
