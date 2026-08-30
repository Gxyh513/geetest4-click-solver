import io
import json
import re
import time
import urllib.parse
from typing import Dict, List, Optional, Tuple
from PIL import Image
import requests


class GeetestWordFetcher:
    """
    极验 4 代文字点选验证码数据与图像抓取器
    """
    BASE_URL = "https://gcaptcha4.geetest.com"
    STATIC_BASE_URL = "https://static.geetest.com"
    DEFAULT_CAPTCHA_ID = "54088bb07d2df3c46b79f80300b0abbe"

    def __init__(self, captcha_id: str = DEFAULT_CAPTCHA_ID, timeout: int = 10):
        self.captcha_id = captcha_id
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://gt4.geetest.com/",
            "Accept": "*/*",
        })

    def fetch_captcha_data(self, captcha_id: Optional[str] = None) -> dict:
        """
        请求 /load 接口获取文字点选验证码元数据
        """
        cid = captcha_id or self.captcha_id
        t = int(time.time() * 1000)
        callback_name = f"geetest_{t}"

        params = {
            "captcha_id": cid,
            "challenge": f"{int(time.time() * 1000)}",
            "client_type": "web",
            "risk_type": "word",
            "lang": "zh",
            "callback": callback_name,
        }

        url = f"{self.BASE_URL}/load"
        resp = self.session.get(url, params=params, timeout=self.timeout)
        resp.raise_for_status()

        # 解析 JSONP 响应
        text = resp.text
        start = text.find("(")
        end = text.rfind(")")
        if start == -1 or end == -1:
            raise ValueError(f"无效的 JSONP 响应: {text[:200]}")

        json_str = text[start + 1 : end]
        res_data = json.loads(json_str)

        if res_data.get("status") != "success":
            raise RuntimeError(f"获取验证码失败: {res_data}")

        return res_data["data"]

    def download_image(self, rel_or_abs_path: str) -> Image.Image:
        """
        根据相对路径或绝对 URL 下载并返回 PIL Image 对象
        """
        if rel_or_abs_path.startswith("http://") or rel_or_abs_path.startswith("https://"):
            url = rel_or_abs_path
        else:
            url = f"{self.STATIC_BASE_URL}/{rel_or_abs_path.lstrip('/')}"

        resp = self.session.get(url, timeout=self.timeout)
        resp.raise_for_status()
        return Image.open(io.BytesIO(resp.content)).convert("RGBA")

    def fetch_challenge(self, captcha_id: Optional[str] = None) -> Tuple[dict, Image.Image, List[Image.Image]]:
        """
        完整流程：获取元数据、下载背景图及提示文字图片列表
        :return: (raw_data, bg_image, ques_images)
        """
        data = self.fetch_captcha_data(captcha_id)

        # 1. 下载背景图
        bg_path = data.get("imgs", "")
        if not bg_path:
            raise ValueError("返回数据中未包含背景图路径 (imgs)")
        bg_image = self.download_image(bg_path)

        # 2. 下载提示文字切片图列表
        ques_paths = data.get("ques", [])
        ques_images = []
        for q_path in ques_paths:
            img = self.download_image(q_path)
            ques_images.append(img)

        return data, bg_image, ques_images
