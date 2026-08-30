import os
import sys
import time
import json
import io
import re
from typing import List, Tuple, Dict, Optional, Union
import cv2
import numpy as np
from PIL import Image
import onnxruntime as ort
import ddddocr

sys.stdout.reconfigure(encoding="utf-8")

SRC_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in locals() else os.getcwd()
BASE_DIR = os.path.abspath(os.path.join(SRC_DIR, "..")) if os.path.basename(SRC_DIR) == "src" else SRC_DIR
WEIGHTS_DIR = os.path.join(BASE_DIR, "weights")

CHINESE_PATTERN = re.compile(r"[\u4e00-\u9fa5]")


def extract_chinese_char(text: str) -> str:
    if not text:
        return ""
    matches = CHINESE_PATTERN.findall(text)
    return matches[0] if matches else ""


def ocr_official_ques_image(q_pil: Image.Image, ocr_engine) -> Tuple[Image.Image, str]:
    q_rgba = q_pil.convert("RGBA")
    arr = np.array(q_rgba)
    alpha = arr[:, :, 3]

    rows = np.where(np.any(alpha > 30, axis=1))[0]
    cols = np.where(np.any(alpha > 30, axis=0))[0]
    if len(rows) and len(cols):
        crop_alpha = alpha[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    else:
        crop_alpha = alpha

    char_img = np.full(crop_alpha.shape, 255, dtype=np.uint8)
    char_img[crop_alpha > 30] = 0

    pil_char = Image.fromarray(char_img)
    pil_char.thumbnail((44, 44), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (64, 64), (255, 255, 255))
    offset = ((64 - pil_char.width) // 2, (64 - pil_char.height) // 2)
    canvas.paste(pil_char, offset)

    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    pred = ocr_engine.classification(buf.getvalue()).strip()
    zh = extract_chinese_char(pred)
    return canvas, zh


def robust_crop_ocr(crop_bgr: np.ndarray, ocr_engine, target_hint: Optional[List[str]] = None) -> str:
    if crop_bgr is None or crop_bgr.size == 0:
        return ""

    h, w = crop_bgr.shape[:2]
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)

    clahe = cv2.createCLAHE(clipLimit=4.0, tileGridSize=(4, 4))
    cl = clahe.apply(gray)

    kernel_small = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    tophat = cv2.morphologyEx(cl, cv2.MORPH_TOPHAT, kernel_small)

    candidates = []

    # 1. Otsu
    _, bin_1 = cv2.threshold(cl, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if np.mean(bin_1) < 127:
        bin_1 = 255 - bin_1
    candidates.append(bin_1)

    # 2. 局部自适应高斯
    bin_2 = cv2.adaptiveThreshold(cl, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 15, 3)
    if np.mean(bin_2) < 127:
        bin_2 = 255 - bin_2
    candidates.append(bin_2)

    # 3. TopHat 去阴影骨架
    _, bin_3 = cv2.threshold(tophat, 30, 255, cv2.THRESH_BINARY)
    bin_3 = 255 - bin_3
    candidates.append(bin_3)

    # 4. HSV 饱和度/明度
    hsv = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2HSV)
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]
    mask_4 = ((sat > 28) | (val > 165)).astype(np.uint8) * 255
    bin_4 = 255 - mask_4
    candidates.append(bin_4)

    votes = {}
    for b_img in candidates:
        p = Image.fromarray(b_img)
        p.thumbnail((46, 46), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (64, 64), (255, 255, 255))
        offset = ((64 - p.width) // 2, (64 - p.height) // 2)
        canvas.paste(p.convert("RGB"), offset)

        buf = io.BytesIO()
        canvas.save(buf, format="PNG")
        res = ocr_engine.classification(buf.getvalue()).strip()
        zh = extract_chinese_char(res)
        if zh:
            weight = 2.0 if (target_hint and zh in target_hint) else 1.0
            votes[zh] = votes.get(zh, 0.0) + weight

    if votes:
        sorted_votes = sorted(votes.items(), key=lambda x: x[1], reverse=True)
        return sorted_votes[0][0]

    return ""


def letterbox(im, new_shape=(320, 320), color=(114, 114, 114)):
    shape = im.shape[:2]
    r = min(new_shape[0] / shape[0], new_shape[1] / shape[1])
    new_unpad = int(round(shape[1] * r)), int(round(shape[0] * r))
    dw, dh = new_shape[1] - new_unpad[0], new_shape[0] - new_unpad[1]
    dw, dh = dw / 2, dh / 2

    if shape[::-1] != new_unpad:
        im = cv2.resize(im, new_unpad, interpolation=cv2.INTER_LINEAR)
    top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
    left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
    im = cv2.copyMakeBorder(im, top, bottom, left, right, cv2.BORDER_CONSTANT, value=color)
    return im, r, (dw, dh)


class ONNXYoloDetector:
    """基于 ONNXRuntime 的超轻量极速 YOLO 检测器 (无需 PyTorch，零庞大依赖)"""
    def __init__(self, onnx_path: str, conf_thres: float = 0.15, iou_thres: float = 0.45):
        self.conf_thres = conf_thres
        self.iou_thres = iou_thres
        sess_options = ort.SessionOptions()
        sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(onnx_path, sess_options, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name

    def detect_boxes(self, img_bgr: np.ndarray) -> List[Tuple[int, int, int, int, float]]:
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
            results.append((x1, y1, x2, y2, float(confidences[i])))

        return results


class CaptchaWordRecognizer:
    def __init__(
        self,
        detector_weights: Optional[str] = None,
        weights_path: Optional[str] = None,
        recognizer_weights: Optional[str] = None,
        conf_thresh: float = 0.15,
    ):
        model_candidate = detector_weights or weights_path
        
        # 查找权重路径
        search_paths = [
            model_candidate,
            os.path.join(WEIGHTS_DIR, "yolo_word.onnx"),
            os.path.join(WEIGHTS_DIR, "yolo_word.pt"),
            os.path.join(BASE_DIR, "weights", "yolo_word.onnx"),
            os.path.join(BASE_DIR, "weights", "yolo_word.pt"),
        ]
        chosen_path = None
        for p in search_paths:
            if p and os.path.exists(p):
                chosen_path = p
                break

        self.conf_thresh = conf_thresh
        self.onnx_detector = None
        self.pt_detector = None

        if chosen_path and chosen_path.endswith(".onnx"):
            self.onnx_detector = ONNXYoloDetector(chosen_path, conf_thres=self.conf_thresh)
        elif chosen_path and chosen_path.endswith(".pt"):
            from ultralytics import YOLO
            self.pt_detector = YOLO(chosen_path)

        self.ocr = ddddocr.DdddOcr(show_ad=False)

    def detect_and_recognize_5(self, im_bgr: np.ndarray, target_hint: Optional[List[str]] = None) -> List[Dict]:
        boxes = []
        if self.onnx_detector is not None:
            boxes = self.onnx_detector.detect_boxes(im_bgr)
        elif self.pt_detector is not None:
            import torch
            res = self.pt_detector.predict(
                source=im_bgr,
                imgsz=320,
                conf=self.conf_thresh,
                device=0 if torch.cuda.is_available() else "cpu",
                verbose=False,
            )
            if res and len(res) > 0 and res[0].boxes is not None:
                r_boxes = res[0].boxes.xyxy.cpu().numpy()
                confs = res[0].boxes.conf.cpu().numpy()
                for b, conf in zip(r_boxes, confs):
                    boxes.append((int(b[0]), int(b[1]), int(b[2]), int(b[3]), float(conf)))

        # NMS 空间去重，选出最佳 5 个字符框
        boxes.sort(key=lambda x: x[4], reverse=True)
        selected = []
        for b in boxes:
            cx, cy = (b[0] + b[2]) // 2, (b[1] + b[3]) // 2
            if not any(np.hypot(cx - (s[0] + s[2]) // 2, cy - (s[1] + s[3]) // 2) < 28 for s in selected):
                selected.append(b)
                if len(selected) == 5:
                    break

        results = []
        for idx, (x1, y1, x2, y2, conf) in enumerate(selected[:5]):
            crop = im_bgr[y1:y2, x1:x2]
            char_zh = robust_crop_ocr(crop, self.ocr, target_hint=target_hint) if crop.size > 0 else ""
            results.append({
                "index": idx + 1,
                "text": char_zh if char_zh else "?",
                "char": char_zh if char_zh else "?",
                "bbox": [x1, y1, x2, y2],
                "center": [(x1 + x2) // 2, (y1 + y2) // 2],
                "confidence": round(conf, 4),
            })
        return results

    def recognize(
        self,
        bg_image: Union[str, np.ndarray, Image.Image],
        target_text: Optional[List[str]] = None,
        ques_imgs: Optional[List[Union[str, np.ndarray, Image.Image]]] = None,
    ) -> Dict:
        if isinstance(bg_image, str):
            im_bgr = cv2.imread(bg_image)
        elif isinstance(bg_image, Image.Image):
            im_bgr = cv2.cvtColor(np.array(bg_image.convert("RGB")), cv2.COLOR_RGB2BGR)
        elif isinstance(bg_image, np.ndarray):
            im_bgr = bg_image
        else:
            raise ValueError("Unsupported bg_image format")

        if im_bgr is None:
            raise FileNotFoundError("无法加载背景图片")

        # 1. 题目提示词解析
        resolved_targets = []
        if target_text and len(target_text) > 0:
            for t in target_text:
                c = extract_chinese_char(t)
                if c:
                    resolved_targets.append(c)
        elif ques_imgs and len(ques_imgs) > 0:
            for idx, q in enumerate(ques_imgs):
                if isinstance(q, str):
                    q_im = Image.open(q)
                elif isinstance(q, np.ndarray):
                    q_im = Image.fromarray(q)
                else:
                    q_im = q
                _, c_zh = ocr_official_ques_image(q_im, self.ocr)
                resolved_targets.append(c_zh if c_zh else f"字_{idx+1}")

        # 2. 定位背景图全部 5 个汉字并逐一识别
        detected_chars = self.detect_and_recognize_5(im_bgr, target_hint=resolved_targets)

        # 3. 题目文字与主图 5 汉字对齐连线
        matched_results = []
        used_indices = set()

        for t_char in resolved_targets:
            best_idx = -1
            for idx, cand in enumerate(detected_chars):
                if idx in used_indices:
                    continue
                if cand["text"] and t_char and cand["text"] == t_char:
                    best_idx = idx
                    break

            if best_idx != -1:
                used_indices.add(best_idx)
                cand = detected_chars[best_idx]
                matched_results.append({
                    "text": t_char,
                    "bbox": cand["bbox"],
                    "center": cand["center"],
                    "confidence": cand["confidence"],
                })
            else:
                unused = [i for i in range(len(detected_chars)) if i not in used_indices]
                if unused:
                    cand = detected_chars[unused[0]]
                    used_indices.add(unused[0])
                    matched_results.append({
                        "text": t_char,
                        "bbox": cand["bbox"],
                        "center": cand["center"],
                        "confidence": 0.50,
                    })

        return {
            "target_text": resolved_targets,
            "characters": detected_chars,
            "matches": matched_results,
        }
