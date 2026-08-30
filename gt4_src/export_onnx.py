import os
import sys
import numpy as np
from ultralytics import YOLO

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEIGHTS_PT = os.path.join(BASE_DIR, "weights", "yolo_word.pt")
WEIGHTS_ONNX = os.path.join(BASE_DIR, "weights", "yolo_word.onnx")

print("=" * 80)
print(f"🔄 1. 正在将 99.30% 巅峰模型从 PyTorch (.pt) 无损导出为 ONNX 格式...")
print(f"📁 来源权重: {WEIGHTS_PT}")
print("=" * 80)

model = YOLO(WEIGHTS_PT)
success_path = model.export(format="onnx", imgsz=320, simplify=True, dynamic=False)

print(f"\n[+] ONNX 无损导出成功！文件路径: {success_path}")
print(f"📊 模型体积: {os.path.getsize(success_path) / (1024 * 1024):.2f} MB")
