import os
import sys
import glob
import cv2
import numpy as np
import onnxruntime as ort
from ultralytics import YOLO

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEIGHTS_PT = os.path.join(BASE_DIR, "weights", "yolo_word.pt")
WEIGHTS_ONNX = os.path.join(BASE_DIR, "weights", "yolo_word.onnx")


def letterbox(im, new_shape=(320, 320), color=(114, 114, 114)):
    shape = im.shape[:2]  # [h, w]
    r = min(new_shape[0] / shape[0], new_shape[1] / shape[1])
    new_unpad = int(round(shape[1] * r)), int(round(shape[0] * r))
    dw, dh = new_shape[1] - new_unpad[0], new_shape[0] - new_unpad[1]
    dw, dh = dw / 2, dh / 2  # divide padding into 2 sides

    if shape[::-1] != new_unpad:
        im = cv2.resize(im, new_unpad, interpolation=cv2.INTER_LINEAR)
    top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
    left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
    im = cv2.copyMakeBorder(im, top, bottom, left, right, cv2.BORDER_CONSTANT, value=color)
    return im, r, (dw, dh)


class ONNXYoloDetector:
    def __init__(self, onnx_path: str, conf_thres: float = 0.25, iou_thres: float = 0.45):
        self.conf_thres = conf_thres
        self.iou_thres = iou_thres
        sess_options = ort.SessionOptions()
        sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(onnx_path, sess_options, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name

    def detect_5_characters(self, img_bgr: np.ndarray):
        h0, w0 = img_bgr.shape[:2]
        img, r, (dw, dh) = letterbox(img_bgr, new_shape=(320, 320))
        
        blob = img[:, :, ::-1].transpose(2, 0, 1).astype(np.float32) / 255.0
        blob = np.expand_dims(blob, 0)
        
        preds = self.session.run(None, {self.input_name: blob})[0][0]  # (5, 2100)
        
        boxes = []
        confidences = []
        for i in range(preds.shape[1]):
            cx, cy, w, h, conf = preds[:, i]
            if conf >= self.conf_thres:
                # 减去 padding 并除以缩放比例 r
                x1 = (cx - w / 2 - dw) / r
                y1 = (cy - h / 2 - dh) / r
                x2 = (cx + w / 2 - dw) / r
                y2 = (cy + h / 2 - dh) / r
                
                x1 = max(0, min(w0, x1))
                y1 = max(0, min(h0, y1))
                x2 = max(0, min(w0, x2))
                y2 = max(0, min(h0, y2))
                
                boxes.append([float(x1), float(y1), float(x2 - x1), float(y2 - y1)])
                confidences.append(float(conf))
                
        if not boxes:
            return []
            
        indices = cv2.dnn.NMSBoxes(boxes, confidences, self.conf_thres, self.iou_thres)
        if len(indices) == 0:
            return []
            
        results = []
        for idx in indices:
            i = int(idx)
            bx, by, bw, bh = boxes[i]
            x1, y1, x2, y2 = int(bx), int(by), int(bx + bw), int(by + bh)
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            results.append({
                "bbox": [x1, y1, x2, y2],
                "center": (cx, cy),
                "confidence": round(confidences[i], 4)
            })
            
        results.sort(key=lambda x: x["confidence"], reverse=True)
        return results[:5]


print("=" * 80)
print("🔬 开始对比 PyTorch (.pt) 与 ONNX (.onnx) 的预测精度与坐标一致性...")
print("=" * 80)

sample_imgs = glob.glob(r"c:\Users\22\Desktop\claude\js-reverse\captcha_word_ocr_system\dataset\images\*.jpg")
if sample_imgs:
    test_img = sample_imgs[0]
    im_bgr = cv2.imread(test_img)
    
    # 1. PyTorch YOLO 推理
    pt_model = YOLO(WEIGHTS_PT)
    pt_res = pt_model.predict(im_bgr, imgsz=320, conf=0.25, verbose=False)[0]
    pt_boxes = pt_res.boxes.xyxy.cpu().numpy().astype(int)
    
    # 2. ONNX YOLO 推理
    onnx_detector = ONNXYoloDetector(WEIGHTS_ONNX)
    onnx_res = onnx_detector.detect_5_characters(im_bgr)
    
    print(f"\n📸 测试图片: {os.path.basename(test_img)}")
    print(f"🔹 PyTorch 检测到目标数: {len(pt_boxes)}")
    print(f"🔹 ONNX    检测到目标数: {len(onnx_res)}")
    print("\n📍 PyTorch Boxes:")
    for b in pt_boxes:
        print(f"   BBox={b.tolist()}, Center=[{(b[0]+b[2])//2}, {(b[1]+b[3])//2}]")
        
    print("\n📍 ONNX Boxes:")
    for item in onnx_res:
        print(f"   BBox={item['bbox']}, Center={list(item['center'])}, Conf={item['confidence']}")
