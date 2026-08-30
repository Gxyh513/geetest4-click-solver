import os
import sys
import math
import itertools
from typing import List, Tuple, Optional, Dict, Any
import cv2
import numpy as np
from PIL import Image
from ultralytics import YOLO


def get_resource_path(rel_path: str) -> str:
    """
    单文件 EXE 模式下的动态权重定位器：
    优先读取 EXE 外部同级目录的 weights 文件，支持训练后免重新打包热替换！
    """
    # 1. 优先读取 EXE 所在目录外部的 weights 文件夹 (单文件 EXE 运行时 sys.executable 为实际 exe 路径)
    exe_dir = os.path.dirname(sys.executable)
    p_exe_weights = os.path.join(exe_dir, rel_path)
    if os.path.exists(p_exe_weights):
        return p_exe_weights

    # 2. 检查 EXE 所在目录同级直接放置的 .pt 文件
    p_exe_root = os.path.join(exe_dir, os.path.basename(rel_path))
    if os.path.exists(p_exe_root):
        return p_exe_root

    # 3. 检查当前 Python 源码或上级工程目录下的 weights 文件夹
    mod_dir = os.path.dirname(os.path.abspath(__file__))
    p_mod_weights = os.path.join(mod_dir, rel_path)
    if os.path.exists(p_mod_weights):
        return p_mod_weights

    # 4. 检查 PyInstaller 内部临时解压目录 (备用兜底)
    if hasattr(sys, "_MEIPASS"):
        p_mei = os.path.join(sys._MEIPASS, rel_path)
        if os.path.exists(p_mei):
            return p_mei

    return rel_path


class YoloWordDetector:
    """
    基于纯 YOLOv8 深度目标检测 + 拓扑对齐的极验点选文字识别器
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        conf_threshold: float = 0.15,
        min_distance: float = 28.0,
    ):
        self.conf_threshold = conf_threshold
        self.min_distance = min_distance

        default_model = get_resource_path(os.path.join("weights", "yolo_word.pt"))
        active_path = model_path if (model_path and os.path.exists(model_path)) else default_model

        if os.path.exists(active_path):
            self.model = YOLO(active_path)
            print(f"[+] 成功加载纯 YOLO 目标检测模型: {active_path}")
        else:
            self.model = None
            print(f"[-] 未找到 YOLO 模型权重: {active_path}")

    def detect_character_boxes(self, bg_image: Image.Image) -> List[Tuple[int, int, int, int]]:
        """使用 YOLOv8 模型定位背景图中所有汉字包围盒"""
        bg_np = cv2.cvtColor(np.array(bg_image.convert("RGB")), cv2.COLOR_RGB2BGR)
        h_orig, w_orig = bg_np.shape[:2]

        boxes = []
        if self.model is not None:
            try:
                res = self.model(bg_image, conf=self.conf_threshold, verbose=False)[0]
                for b in res.boxes.xyxy.cpu().numpy():
                    x1, y1, x2, y2 = map(int, b[:4])
                    # 规整化尺寸
                    cx = (x1 + x2) // 2
                    cy = (y1 + y2) // 2
                    bw = max(38, min(56, x2 - x1))
                    bh = max(38, min(56, y2 - y1))
                    x1 = max(0, min(w_orig - bw, cx - bw // 2))
                    y1 = max(0, min(h_orig - bh, cy - bh // 2))
                    x2 = x1 + bw
                    y2 = y1 + bh
                    boxes.append((x1, y1, x2, y2))
            except Exception as e:
                print(f"[-] YOLO 检测异常: {e}")

        # 若模型检出不足，采用色彩显著性连通域后备
        if len(boxes) < 3:
            hsv = cv2.cvtColor(bg_np, cv2.COLOR_BGR2HSV)
            sat = hsv[:, :, 1]
            val = hsv[:, :, 2]
            gray = cv2.cvtColor(bg_np, cv2.COLOR_BGR2GRAY)
            clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(6, 6))
            cl_gray = clahe.apply(gray)
            grad = cv2.morphologyEx(cl_gray, cv2.MORPH_GRADIENT, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
            grad_thresh = cv2.adaptiveThreshold(grad, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 9, -2)
            color_mask = ((sat > 20) | (val > 165)).astype(np.uint8) * 255
            combined = cv2.bitwise_and(color_mask, grad_thresh)
            kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (4, 4))
            dilated = cv2.dilate(combined, kernel, iterations=2)
            contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            for c in contours:
                bx, by, bw, bh = cv2.boundingRect(c)
                area = bw * bh
                if 280 < area < 5500 and 16 < bw < 85 and 16 < bh < 85:
                    cx, cy = bx + bw // 2, by + bh // 2
                    is_new = True
                    for eb in boxes:
                        ecx, ecy = (eb[0] + eb[2]) // 2, (eb[1] + eb[3]) // 2
                        if abs(cx - ecx) < 22 and abs(cy - ecy) < 22:
                            is_new = False
                            break
                    if is_new:
                        bw = max(38, min(56, bw))
                        bh = max(38, min(56, bh))
                        x1 = max(0, min(w_orig - bw, cx - bw // 2))
                        y1 = max(0, min(h_orig - bh, cy - bh // 2))
                        boxes.append((x1, y1, x1 + bw, y1 + bh))

        return boxes

    def _extract_glyph_edge(self, q_img: Image.Image, size=(48, 48)) -> np.ndarray:
        q_np = np.array(q_img)
        alpha = q_np[:, :, 3] if q_np.shape[2] == 4 else cv2.cvtColor(q_np, cv2.COLOR_RGB2GRAY)
        rows = np.where(np.any(alpha > 25, axis=1))[0]
        cols = np.where(np.any(alpha > 25, axis=0))[0]
        if len(rows) and len(cols):
            cropped = alpha[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
        else:
            cropped = alpha
        _, bin_g = cv2.threshold(cropped, 30, 255, cv2.THRESH_BINARY)
        edge = cv2.Canny(bin_g, 50, 160)
        return cv2.resize(edge, size)

    def _extract_roi_edge(self, roi_bgr: np.ndarray, size=(48, 48)) -> np.ndarray:
        hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
        sat = hsv[:, :, 1]
        val = hsv[:, :, 2]
        color_mask = ((sat > 20) | (val > 160)).astype(np.uint8) * 255
        gray = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(4, 4))
        cl_gray = clahe.apply(gray)
        edge = cv2.Canny(cl_gray, 50, 160)
        stroke = cv2.bitwise_and(color_mask, edge)
        return cv2.resize(stroke, size)

    def _compute_similarity(self, glyph_edge: np.ndarray, roi_edge: np.ndarray) -> float:
        # 多角度多尺度模板匹配
        best_s = 0.0
        for ang in [-12, 0, 12]:
            if ang == 0:
                rot_g = glyph_edge
            else:
                M = cv2.getRotationMatrix2D((24, 24), ang, 1.0)
                rot_g = cv2.warpAffine(glyph_edge, M, (48, 48))

            for scale in [0.9, 1.0, 1.1]:
                nw, nh = int(48 * scale), int(48 * scale)
                if nw > 46 or nh > 46:
                    scaled = cv2.resize(rot_g, (44, 44))
                    res = cv2.matchTemplate(roi_edge, scaled, cv2.TM_CCOEFF_NORMED)
                    best_s = max(best_s, float(np.max(res)))
                else:
                    res = cv2.matchTemplate(roi_edge, cv2.resize(rot_g, (nw, nh)), cv2.TM_CCOEFF_NORMED)
                    best_s = max(best_s, float(np.max(res)))

        # 1D 投影相关性
        proj_y1 = np.sum(glyph_edge, axis=1).astype(float)
        proj_y2 = np.sum(roi_edge, axis=1).astype(float)
        proj_x1 = np.sum(glyph_edge, axis=0).astype(float)
        proj_x2 = np.sum(roi_edge, axis=0).astype(float)
        std_y1, std_y2 = np.std(proj_y1), np.std(proj_y2)
        std_x1, std_x2 = np.std(proj_x1), np.std(proj_x2)
        cy = np.corrcoef(proj_y1, proj_y2)[0, 1] if std_y1 > 1e-4 and std_y2 > 1e-4 else 0.0
        cx = np.corrcoef(proj_x1, proj_x2)[0, 1] if std_x1 > 1e-4 and std_x2 > 1e-4 else 0.0
        proj_score = 0.5 * (max(0.0, float(cy)) + max(0.0, float(cx)))

        return 0.60 * max(0.0, best_s) + 0.40 * proj_score

    def detect_and_match(
        self,
        bg_image: Image.Image,
        ques_images: List[Image.Image],
    ) -> List[Tuple[int, int]]:
        """
        纯 YOLO 端到端检测与全局最优全排列匹配
        """
        boxes = self.detect_character_boxes(bg_image)
        N_q = len(ques_images)
        N_b = len(boxes)

        if not boxes:
            return [(60 + i * 60, 100) for i in range(N_q)]

        bg_np = cv2.cvtColor(np.array(bg_image.convert("RGB")), cv2.COLOR_RGB2BGR)

        # 提取提示字边缘
        glyph_edges = [self._extract_glyph_edge(q) for q in ques_images]

        # 提取候选框边缘与中心点
        box_edges = []
        box_centers = []
        for b in boxes:
            x1, y1, x2, y2 = b
            roi = bg_np[y1:y2, x1:x2]
            box_edges.append(self._extract_roi_edge(roi))
            box_centers.append(((x1 + x2) // 2, (y1 + y2) // 2))

        # 计算打分矩阵
        score_matrix = np.zeros((N_q, N_b), dtype=float)
        for i in range(N_q):
            for j in range(N_b):
                score_matrix[i, j] = self._compute_similarity(glyph_edges[i], box_edges[j])

        # 全局最优全排列分配
        if N_b >= N_q:
            best_perm = None
            best_sum = -1e9
            for perm in itertools.permutations(range(N_b), N_q):
                s = sum(score_matrix[i, perm[i]] for i in range(N_q))
                if s > best_sum:
                    best_sum = s
                    best_perm = perm
            return [box_centers[j] for j in best_perm]
        else:
            assigned = []
            for i in range(N_q):
                if i < N_b:
                    assigned.append(box_centers[i])
                else:
                    assigned.append((60 + i * 60, 100))
            return assigned
