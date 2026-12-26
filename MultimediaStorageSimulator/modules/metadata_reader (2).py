from pathlib import Path
import subprocess
import json

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff", ".webp"}
VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".mpeg", ".mpg"}

def _image_metadata(path):
    try:
        from PIL import Image
        with Image.open(path) as img:
            return {"width": img.width, "height": img.height, "resolution": f"{img.width}x{img.height}"}
    except Exception:
        return {"width": None, "height": None, "resolution": "Unavailable"}

def _video_metadata(path):
    # ffprobe is optional. If unavailable, file name/type/size are still reported.
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=15, check=True
        )
        info = json.loads(proc.stdout)
        stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
        duration = info.get("format", {}).get("duration")
        width, height = stream.get("width"), stream.get("height")
        return {
            "width": width, "height": height,
            "resolution": f"{width}x{height}" if width and height else "Unavailable",
            "duration_seconds": float(duration) if duration else None
        }
    except Exception:
        return {"width": None, "height": None, "resolution": "Unavailable", "duration_seconds": None}

def scan_media_files(paths):
    records = []
    for raw in paths:
        path = Path(raw)
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        kind = "Image" if suffix in IMAGE_EXTS else ("Video" if suffix in VIDEO_EXTS else "Other")
        row = {
            "filename": path.name,
            "extension": suffix or "No extension",
            "type": kind,
            "size_bytes": path.stat().st_size,
            "size_mb": round(path.stat().st_size / (1024 ** 2), 4),
            "resolution": "Not applicable",
            "duration_seconds": None,
            "source_path": str(path.resolve())
        }
        if kind == "Image":
            row.update(_image_metadata(path))
        elif kind == "Video":
            row.update(_video_metadata(path))
        records.append(row)
    return records
