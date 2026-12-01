"""生成应用图标 app.ico —— 深色底 + 上扬柱状图，呼应「薪酬洞察」。

用法：.venv\\Scripts\\python.exe build\\make_icon.py
"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "app.ico")

BASE = 512
img = Image.new("RGBA", (BASE, BASE), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 圆角底板
bg = (13, 20, 33, 255)
d.rounded_rectangle([0, 0, BASE - 1, BASE - 1], radius=96, fill=bg)

# 顶部高光条
d.rounded_rectangle([0, 0, BASE - 1, 40], radius=20, fill=(24, 38, 62, 255))

# 柱状图：四根递增高柱
bars = [
    (96, 336, 168, 424, (56, 122, 159, 255)),
    (192, 268, 264, 424, (58, 168, 190, 255)),
    (288, 196, 360, 424, (74, 214, 202, 255)),
    (384, 116, 456, 424, (143, 240, 214, 255)),
]
for x0, y0, x1, y1, color in bars:
    d.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=color)

# 趋势线 + 顶点
pts = [(132, 300), (228, 232), (324, 160), (420, 84)]
d.line(pts, fill=(255, 214, 102, 255), width=18, joint="curve")
for x, y in pts:
    d.ellipse([x - 18, y - 18, x + 18, y + 18], fill=(255, 235, 168, 255))

# 基线
d.rounded_rectangle([80, 440, 472, 456], radius=8, fill=(90, 112, 140, 255))

img.save(OUT, sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                     (64, 64), (128, 128), (256, 256)])
print("icon ->", OUT, os.path.getsize(OUT), "bytes")
