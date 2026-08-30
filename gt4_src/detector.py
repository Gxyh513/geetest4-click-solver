import os
import sys
from typing import List, Tuple, Optional
from PIL import Image

if getattr(sys, 'frozen', False):
    CURRENT_DIR = os.path.dirname(sys.executable)
else:
    CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))

if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from captcha_ocr_engine import CaptchaWordRecognizer


class GeetestWordDetector:
    """
    极验 4 代文字点选两阶段智能识别定位引擎
    (单类别 text 文本检测 + 中文 OCR 字符识别 + 目标序列有序匹配)
    """

    def __init__(
        self,
        detector_weights: Optional[str] = None,
        recognizer_weights: Optional[str] = None,
    ):
        candidates = [
            detector_weights,
            os.path.join(CURRENT_DIR, "weights", "yolo_word.onnx"),
            os.path.join(CURRENT_DIR, "weights", "yolo_word.pt"),
            os.path.join(CURRENT_DIR, "yolo_word.onnx"),
            os.path.join(CURRENT_DIR, "yolo_word.pt"),
        ]
        det_path = None
        for c in candidates:
            if c and os.path.exists(c):
                det_path = c
                break
        if not det_path:
            det_path = os.path.join(CURRENT_DIR, "weights", "yolo_word.onnx")

        self.engine = CaptchaWordRecognizer(detector_weights=det_path)

    def detect_word_coordinates(
        self,
        bg_image: Image.Image,
        ques_images: List[Image.Image],
    ) -> List[Tuple[int, int]]:
        """
        在 300x200 背景图中定位各个提示文字的中心点选坐标序列 [(x1, y1), (x2, y2), ...]
        """
        res = self.engine.recognize(bg_image=bg_image, ques_imgs=ques_images)
        matches = res.get("matches", [])

        coords = []
        for m in matches:
            bbox = m.get("bbox", [0, 0, 0, 0])
            cx = (bbox[0] + bbox[2]) // 2
            cy = (bbox[1] + bbox[3]) // 2
            coords.append((int(cx), int(cy)))

        return coords
