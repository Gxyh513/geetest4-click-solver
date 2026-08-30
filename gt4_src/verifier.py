import json
import time
import urllib.parse
from typing import Dict, Any, List, Tuple, Optional
import requests

from crypto import GeetestWordPayloadBuilder


class GeetestWordVerifier:
    """
    极验 4 代文字点选 /verify 提交校验客户端
    """
    BASE_URL = "https://gcaptcha4.geetest.com"

    def __init__(self, timeout: int = 12):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://gt4.geetest.com/",
            "Accept": "*/*",
        })

    def verify(
        self,
        captcha_id: str,
        load_data: dict,
        click_points: List[Tuple[int, int]],
    ) -> Dict[str, Any]:
        """
        根据用户在 (300, 200) 图像上的点选坐标提交 /verify 校验
        :param captcha_id: 验证码实例 ID
        :param load_data: /load 接口返回的原始 data 字典
        :param click_points: 点选坐标序列 [(x1, y1), (x2, y2), ...]
        :return: 服务端校验返回结果字典
        """
        lot_number = load_data["lot_number"]
        pow_detail = load_data["pow_detail"]
        payload_token = load_data["payload"]
        process_token = load_data["process_token"]

        # 1. 组装并加密生成 w 密文
        w_cipher, plain_dict = GeetestWordPayloadBuilder.build_w(
            points=click_points,
            lot_number=lot_number,
            pow_detail=pow_detail,
            captcha_id=captcha_id,
        )

        # 2. 构造 /verify 请求参数
        t = int(time.time() * 1000)
        callback_name = f"geetest_{t}"

        params = {
            "captcha_id": captcha_id,
            "client_type": "web",
            "lot_number": lot_number,
            "risk_type": "word",
            "payload": payload_token,
            "process_token": process_token,
            "payload_protocol": 1,
            "pt": "1",
            "w": w_cipher,
            "callback": callback_name,
        }

        url = f"{self.BASE_URL}/verify"
        resp = self.session.get(url, params=params, timeout=self.timeout)
        resp.raise_for_status()

        # 3. 解析 JSONP 响应
        text = resp.text
        start = text.find("(")
        end = text.rfind(")")
        if start == -1 or end == -1:
            raise ValueError(f"无效的 /verify 响应: {text}")

        res_json = json.loads(text[start + 1 : end])
        return {
            "response": res_json,
            "plain_payload": plain_dict,
            "w_length": len(w_cipher),
        }
