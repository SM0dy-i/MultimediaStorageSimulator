from pathlib import Path
import hashlib
import time

def _xor_blocks(blocks, size):
    result = bytearray(size)
    for block in blocks:
        if len(block) != size:
            raise ValueError("A RAID 5 block is missing or has an unexpected size.")
        for i, byte in enumerate(block):
            result[i] ^= byte
    return bytes(result)

def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def rebuild_raid5_disk(run_result, failed_disk_id):
    if run_result.get("raid_level") != "RAID 5":
        raise ValueError("Recovery is implemented for RAID 5 runs only.")
    manifest = run_result["manifest"]
    n = int(manifest["num_disks"])
    failed = int(failed_disk_id)
    if failed < 0 or failed >= n:
        raise ValueError(f"Disk ID must be between 0 and {n-1}.")
    root = Path(run_result["workspace"]) / "virtual_disks"
    block_size = int(manifest["chunk_size_bytes"])
    started = time.perf_counter()
    recovered = 0

    for stripe in manifest["raid5_stripes"]:
        rel = stripe["disk_paths"][str(failed)]
        target = root / f"disk_{failed}" / rel
        if target.exists():
            target.unlink()
        survivors = []
        for disk_id in range(n):
            if disk_id == failed:
                continue
            source = root / f"disk_{disk_id}" / stripe["disk_paths"][str(disk_id)]
            if not source.exists():
                raise ValueError(f"Cannot rebuild: surviving disk {disk_id} is missing stripe {stripe['stripe']}.")
            survivors.append(source.read_bytes())
        rebuilt = _xor_blocks(survivors, block_size)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(rebuilt)
        expected_hash = stripe.get("sha256_by_disk", {}).get(str(failed))
        if expected_hash and hashlib.sha256(rebuilt).hexdigest() != expected_hash:
            raise ValueError(f"Rebuild integrity check failed for stripe {stripe['stripe']}.")
        recovered += 1

    elapsed = time.perf_counter() - started
    integrity = True
    for stripe in manifest["raid5_stripes"]:
        check = root / f"disk_{failed}" / stripe["disk_paths"][str(failed)]
        expected_hash = stripe.get("sha256_by_disk", {}).get(str(failed))
        if (not check.exists() or check.stat().st_size != block_size or
                (expected_hash and _sha256(check) != expected_hash)):
            integrity = False
            break
    return {
        "recovered_blocks": recovered,
        "recovery_seconds": elapsed,
        "integrity_ok": integrity,
        "message": "Reconstructed disk blocks from the surviving blocks using XOR parity."
    }
