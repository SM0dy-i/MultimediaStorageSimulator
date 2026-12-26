from pathlib import Path
from PIL import Image
import random

out = Path("sample_media")
out.mkdir(exist_ok=True)
for i in range(3):
    img = Image.new("RGB", (640 + i*100, 480 + i*50), (40+i*50, 90, 150))
    img.save(out / f"sample_{i+1}.jpg", quality=88)
print(f"Created sample images in: {out.resolve()}")
