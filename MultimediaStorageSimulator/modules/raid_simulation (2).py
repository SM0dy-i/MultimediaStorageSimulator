from pathlib import Path
import hashlib
import json
import math
import queue
import shutil
import threading
import time
import uuid

from modules.raid_calculations import capacity_report

def _xor_bytes(blocks, block_size):
    out = bytearray(block_size)
    for block in blocks:
        for i, value in enumerate(block):
            out[i] ^= value
    return bytes(out)

def _write_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)

def _read_chunks(path, chunk_size):
    with open(path, "rb") as f:
        index = 0
        while True:
            block = f.read(chunk_size)
            if not block:
                break
            yield index, block
            index += 1

def _copy_file(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)

def run_raid_simulation(paths, raid_level, num_disks, disk_size_gb, chunk_size_kb, workspace, progress=None):
    n = int(num_disks)
    chunk_size = int(chunk_size_kb) * 1024
    if chunk_size < 1024:
        raise ValueError("Chunk size must be at least 1 KB.")
    if raid_level == "RAID 5" and n < 3:
        raise ValueError("RAID 5 requires at least 3 disks.")
    if raid_level == "RAID 1" and n < 2:
        raise ValueError("RAID 1 requires at least 2 disks.")

    paths = [Path(p) for p in paths if Path(p).is_file()]
    if not paths:
        raise ValueError("No valid files were supplied.")
    total_bytes = sum(p.stat().st_size for p in paths)
    cap = capacity_report(n, disk_size_gb, raid_level)
    if total_bytes > cap["usable_capacity_gb"] * (1024 ** 3):
        raise ValueError("Selected files exceed the estimated usable capacity.")

    run_id = uuid.uuid4().hex[:10]
    run_root = Path(workspace) / f"run_{run_id}"
    disks_root = run_root / "virtual_disks"
    for disk_id in range(n):
        (disks_root / f"disk_{disk_id}").mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()
    log = [f"Run {run_id}: {raid_level}, {n} virtual disks, chunk size {chunk_size_kb} KB."]
    manifest = {
        "run_id": run_id, "raid_level": raid_level, "num_disks": n,
        "chunk_size_bytes": chunk_size, "files": [], "raid5_stripes": []
    }

    if raid_level == "RAID 0":
        tasks = []
        global_chunk = 0
        for file_index, src in enumerate(paths):
            file_info = {"filename": src.name, "size_bytes": src.stat().st_size, "sha256": _sha256(src), "chunks": []}
            for chunk_index, block in _read_chunks(src, chunk_size):
                disk_id = global_chunk % n
                rel = f"chunk_{global_chunk:08d}.bin"
                dst = disks_root / f"disk_{disk_id}" / rel
                file_info["chunks"].append({"disk": disk_id, "path": rel, "size": len(block)})
                tasks.append((dst, block))
                global_chunk += 1
            manifest["files"].append(file_info)
        _parallel_writes(tasks, progress)
        log.append(f"Distributed {global_chunk} chunks across {n} disks.")

    elif raid_level == "RAID 1":
        tasks = []
        pair_count = n // 2
        for file_index, src in enumerate(paths):
            pair = file_index % pair_count
            disks = [pair * 2, pair * 2 + 1]
            rel = f"file_{file_index:05d}_{src.name}"
            for disk_id in disks:
                tasks.append((disks_root / f"disk_{disk_id}" / rel, src))
            manifest["files"].append({
                "filename": src.name, "size_bytes": src.stat().st_size,
                "sha256": _sha256(src), "mirror_disks": disks, "relative_path": rel
            })
        _parallel_copies(tasks, progress)
        log.append(f"Wrote {len(paths)} files to mirrored disk pairs.")

    elif raid_level == "RAID 5":
        data_disks = n - 1
        stripe_index = 0
        file_entries = []
        # Flatten file chunks while retaining source-file identity and chunk number.
        all_blocks = []
        for file_index, src in enumerate(paths):
            file_info = {"filename": src.name, "size_bytes": src.stat().st_size, "sha256": _sha256(src), "chunks": []}
            for chunk_index, block in _read_chunks(src, chunk_size):
                all_blocks.append((file_index, chunk_index, block))
            file_entries.append(file_info)
        stripe_count = math.ceil(len(all_blocks) / data_disks) if all_blocks else 0
        raid5_write_tasks = []
        for stripe in range(stripe_count):
            parity_disk = stripe % n
            data_positions = [d for d in range(n) if d != parity_disk]
            stripe_blocks = all_blocks[stripe * data_disks:(stripe + 1) * data_disks]
            padded = []
            for pos, disk_id in enumerate(data_positions):
                rel = f"stripe_{stripe:08d}.bin"
                if pos < len(stripe_blocks):
                    file_index, chunk_index, block = stripe_blocks[pos]
                    padded_block = block.ljust(chunk_size, bytes([0]))
                    file_entries[file_index]["chunks"].append({
                        "stripe": stripe, "disk": disk_id, "path": rel,
                        "size": len(block), "chunk_index": chunk_index
                    })
                else:
                    padded_block = bytes(chunk_size)
                raid5_write_tasks.append((disks_root / f"disk_{disk_id}" / rel, padded_block))
                padded.append(padded_block)
            parity = _xor_bytes(padded, chunk_size)
            parity_rel = f"stripe_{stripe:08d}.bin"
            raid5_write_tasks.append((disks_root / f"disk_{parity_disk}" / parity_rel, parity))
            physical_blocks = {}
            for pos, disk_id in enumerate(data_positions):
                physical_blocks[str(disk_id)] = padded[pos]
            physical_blocks[str(parity_disk)] = parity
            manifest["raid5_stripes"].append({
                "stripe": stripe, "parity_disk": parity_disk,
                "disk_paths": {str(d): f"stripe_{stripe:08d}.bin" for d in range(n)},
                "sha256_by_disk": {
                    str(d): hashlib.sha256(block).hexdigest()
                    for d, block in physical_blocks.items() 
                }
            })
            stripe_index += 1
        _parallel_writes(raid5_write_tasks, progress)
        manifest["files"] = file_entries
        log.append(f"Wrote {len(all_blocks)} data chunks across {stripe_count} RAID 5 stripes and generated parity.")

    elapsed = max(time.perf_counter() - started, 1e-9)
    manifest_path = run_root / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    throughput = (total_bytes / (1024 ** 2)) / elapsed
    result = {
        "run_id": run_id, "raid_level": raid_level, "num_disks": n,
        "disk_size_gb": float(disk_size_gb), "chunk_size_kb": int(chunk_size_kb),
        "file_count": len(paths), "data_size_bytes": total_bytes,
        "data_size_mb": total_bytes / (1024 ** 2),
        "elapsed_seconds": elapsed, "throughput_mbps": throughput,
        "capacity": cap, "workspace": str(run_root),
        "manifest_path": str(manifest_path), "manifest": manifest,
        "log": log + [f"Elapsed: {elapsed:.4f} seconds.", f"Throughput: {throughput:.3f} MB/s."],
        "status": "Completed"
    }
    return result

def _run_multithreaded(tasks, worker_fn, progress=None, desc_prefix="Working"):
    """Run (args) tasks across up to 8 explicit threading.Thread workers."""
    if not tasks:
        return
    total = len(tasks)
    task_queue = queue.Queue()
    for item in tasks:
        task_queue.put(item)

    errors = []
    lock = threading.Lock()
    done = 0

    def _worker():
        nonlocal done
        while True:
            with lock:
                if errors:
                    return
            try:
                args = task_queue.get_nowait()
            except queue.Empty:
                return
            try:
                worker_fn(*args)
            except Exception as exc:
                with lock:
                    errors.append(exc)
            finally:
                with lock:
                    done += 1
                    if progress:
                        progress(done / total, desc=f"{desc_prefix} {done}/{total}")
                task_queue.task_done()

    threads = [threading.Thread(target=_worker) for _ in range(min(8, total))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    if errors:
        raise errors[0]

def _parallel_writes(tasks, progress=None):
    """Write byte chunks concurrently using multithreading."""
    _run_multithreaded(tasks, _write_bytes, progress, "Writing chunk")

def _parallel_copies(tasks, progress=None):
    """Copy mirrored files concurrently using multithreading."""
    # RAID 1 queues tasks as (dst, src), while _copy_file expects (src, dst).
    _run_multithreaded([(src, dst) for dst, src in tasks], _copy_file, progress, "Copying mirror")

def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()
