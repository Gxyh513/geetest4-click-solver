import base64
import gzip
import hashlib
import hmac
import json
import math
import random
import re
import secrets
import string
import time
from typing import List, Tuple, Dict, Any
from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad


class GeetestV4Crypto:
    """极验 4 代 AES-128-CBC + RSA (PKCS#1 v1.5) 混合加密标准实现"""

    RSA_PUBKEY_HEX = (
        "00C1E3934D1614465B33053E7F48EE4EC87B14B95EF88947713D25EECBFF7E74C7977D02DC1D9451"
        "F79DD5D1C10C29ACB6A9B4D6FB7D0A0279B6719E1772565F09AF627715919221AEF91899CAE08C0D"
        "686D748B20A3603BE2318CA6BC2B59706592A9219D0BF05C9F65023A21D2330807252AE0066D59CE"
        "EFA5F2748EA80BAB81"
    )
    DEFAULT_EXPONENT = 65537
    DEFAULT_IV = b"0000000000000000"

    @classmethod
    def aes_encrypt(cls, plaintext: str, key: str) -> str:
        """AES-128-CBC 加密 (PKCS7 填充，默认 IV 为 16 个 '0' 字符)"""
        cipher = AES.new(key.encode("utf-8"), AES.MODE_CBC, iv=cls.DEFAULT_IV)
        padded = pad(plaintext.encode("utf-8"), AES.block_size, style="pkcs7")
        return cipher.encrypt(padded).hex()

    @classmethod
    def rsa_encrypt_pkcs1(cls, key_str: str) -> str:
        """RSA PKCS#1 v1.5 填充加密 (256 位十六进制)"""
        n = int(cls.RSA_PUBKEY_HEX, 16)
        e = cls.DEFAULT_EXPONENT
        rsa_key = RSA.construct((n, e))
        cipher = PKCS1_v1_5.new(rsa_key)
        enc_bytes = cipher.encrypt(key_str.encode("utf-8"))
        return enc_bytes.hex().zfill(256)

    @classmethod
    def generate_w(cls, payload_dict: dict) -> Tuple[str, str]:
        """
        生成极验 4 代最终 w 密文:
        w = enc_payload (AES 密文) + enc_key (RSA PKCS#1 v1.5 加密 Key，固定 256 位)
        """
        aes_key = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(16))
        enc_key = cls.rsa_encrypt_pkcs1(aes_key)

        json_str = json.dumps(payload_dict, separators=(",", ":"), ensure_ascii=False)
        enc_payload = cls.aes_encrypt(json_str, aes_key)

        w = enc_payload + enc_key
        return w, aes_key


class GeetestV4PoW:
    """极验 4 代工作量证明 (Proof of Work) 求解器"""

    @staticmethod
    def solve(pow_detail: dict, captcha_id: str, lot_number: str) -> Tuple[str, str]:
        version = pow_detail.get("version", "1")
        bits = pow_detail.get("bits", 8)
        hashfunc = pow_detail.get("hashfunc", "sha256")
        datetime_str = pow_detail.get("datetime", "")

        prefix = f"{version}|{bits}|{hashfunc}|{datetime_str}|{captcha_id}|{lot_number}||"
        target_zeros = bits // 4
        nonce = 0
        while True:
            msg = f"{prefix}{nonce}"
            digest = hashlib.sha256(msg.encode("utf-8")).hexdigest()
            if digest.startswith("0" * target_zeros):
                return msg, digest
            nonce += 1


class GeetestWordTrajectory:
    """极验文字点选 2D 拟人多点贝塞尔曲线轨迹生成器"""

    @staticmethod
    def _bezier_curve(p0: Tuple[float, float], p1: Tuple[float, float], p2: Tuple[float, float], p3: Tuple[float, float], t: float) -> Tuple[float, float]:
        """三次贝塞尔曲线插值计算"""
        u = 1 - t
        tt = t * t
        uu = u * u
        uuu = uu * u
        ttt = tt * t

        x = uuu * p0[0] + 3 * uu * t * p1[0] + 3 * u * tt * p2[0] + ttt * p3[0]
        y = uuu * p0[1] + 3 * uu * t * p1[1] + 3 * u * tt * p2[1] + ttt * p3[1]
        return x, y

    @classmethod
    def generate_2d_track(cls, target_points: List[Tuple[int, int]]) -> Tuple[List[List[Any]], int]:
        """
        根据给定的目标点选坐标序列生成平滑拟人化鼠标移动与点击轨迹
        :param target_points: [(x1, y1), (x2, y2), (x3, y3), ...]
        :return: (p_tracks, total_passtime)
        """
        if not target_points:
            target_points = [(150, 100)]

        p_tracks = [[0, 0, 0, 0]]
        current_pos = (random.randint(10, 40), random.randint(10, 40))
        current_t = random.randint(50, 120)

        for target in target_points:
            # 规划从当前位置移动到目标位置的控制点
            p0 = current_pos
            p3 = (float(target[0]), float(target[1]))

            # 随机扰动生成控制点 p1, p2
            dx = p3[0] - p0[0]
            dy = p3[1] - p0[1]
            dist = math.hypot(dx, dy)
            steps = max(12, int(dist / 8) + random.randint(4, 8))

            p1 = (p0[0] + dx * 0.25 + random.uniform(-15, 15), p0[1] + dy * 0.25 + random.uniform(-15, 15))
            p2 = (p0[0] + dx * 0.75 + random.uniform(-15, 15), p0[1] + dy * 0.75 + random.uniform(-15, 15))

            prev_x, prev_y = p0
            for i in range(1, steps + 1):
                t = i / steps
                # 缓动曲线模拟
                ease_t = 0.5 - 0.5 * math.cos(math.pi * t)
                bx, by = cls._bezier_curve(p0, p1, p2, p3, ease_t)
                bx += random.uniform(-0.6, 0.6)
                by += random.uniform(-0.6, 0.6)

                move_x = round(bx - prev_x, 2)
                dt = random.randint(10, 22)
                current_t += dt
                p_tracks.append([round(bx, 2), round(by, 2), move_x, dt])
                prev_x, prev_y = bx, by

            # 到达目标点并执行点击（模拟停留微抖动）
            for _ in range(random.randint(2, 3)):
                dt = random.randint(30, 70)
                current_t += dt
                p_tracks.append([round(p3[0], 2), round(p3[1], 2), 0, dt])

            current_pos = p3

        passtime = int(current_t)
        return p_tracks, passtime


class GeetestV4TD:
    """生成 Gzip + Base64 压缩的轨迹数据 td 与 HMAC 签名"""

    @staticmethod
    def build_td_and_sign(p_tracks: list, lot_number: str) -> Tuple[str, str]:
        now_ms = int(time.time() * 1000)
        td_obj = {
            "m": 1,
            "w": 0,
            "h": 0,
            "s": now_ms - 350,
            "e": now_ms,
            "p": p_tracks,
        }
        json_bytes = json.dumps(td_obj, separators=(",", ":")).encode("utf-8")
        gzip_bytes = gzip.compress(json_bytes)
        td = base64.b64encode(gzip_bytes).decode("utf-8")
        td_sign = hmac.new(lot_number.encode("utf-8"), td.encode("utf-8"), hashlib.sha256).hexdigest()
        return td, td_sign


class GeetestV4DynamicLot:
    """解析 lot_number 构造动态混淆字段"""

    DEFAULT_K_TEMPLATE = "(n[5:7]+n[7:9])+.+(n[20:27])+.+(n[10:10]+n[12:12]+n[3:3]+n[7:7])"
    DEFAULT_V_TEMPLATE = "n[7:14]"

    @classmethod
    def parse_slice(cls, n: str, expr: str) -> str:
        tokens = re.findall(r"n\[(\d+):(\d+)\]", expr)
        res = ""
        for start, end in tokens:
            s, e = int(start), int(end)
            res += n[s : e + 1]
        return res

    @classmethod
    def build_nested_lot(cls, lot_number: str) -> dict:
        parts = cls.DEFAULT_K_TEMPLATE.split(".+")
        k_parts = [cls.parse_slice(lot_number, p) for p in parts]
        v_val = cls.parse_slice(lot_number, cls.DEFAULT_V_TEMPLATE)

        res = {}
        curr = res
        for i, p in enumerate(k_parts):
            if i == len(k_parts) - 1:
                curr[p] = v_val
            else:
                curr[p] = {}
                curr = curr[p]
        return res


class GeetestWordPayloadBuilder:
    """组装文字点选 /verify 核心 payload 与生成 w 参数"""

    @classmethod
    def format_userresponse(cls, points: List[Tuple[int, int]]) -> List[List[int]]:
        """
        按极验 4 代规范将 (300, 200) 原始坐标转换为 userresponse 格式：
        x -> round((x / 300) * 10000)
        y -> round((y / 200) * 10000)
        """
        resp = []
        for x, y in points:
            px = int(round((x / 300.0) * 10000))
            py = int(round((y / 200.0) * 10000))
            resp.append([px, py])
        return resp

    @classmethod
    def build_w(
        cls,
        points: List[Tuple[int, int]],
        lot_number: str,
        pow_detail: dict,
        captcha_id: str = "54088bb07d2df3c46b79f80300b0abbe",
    ) -> Tuple[str, dict]:
        """
        构建文字点选验证 payload 并返回 w 密文与明文字典
        """
        # 1. 生成 2D 轨迹与耗时
        p_tracks, passtime = GeetestWordTrajectory.generate_2d_track(points)

        # 2. 转换用户点选坐标
        userresponse = cls.format_userresponse(points)

        # 3. 求解 PoW
        pow_msg, pow_sign = GeetestV4PoW.solve(pow_detail, captcha_id, lot_number)

        # 4. 生成 td 与签名
        td, td_sign = GeetestV4TD.build_td_and_sign(p_tracks, lot_number)

        # 5. 生成动态 lot 混淆
        dynamic_lot = GeetestV4DynamicLot.build_nested_lot(lot_number)

        # 6. 组装明文字典
        payload_dict = {
            "setLeft": 0,
            "passtime": passtime,
            "userresponse": userresponse,
            "device_id": "00000000000000000000000000000000",
            "lot_number": lot_number,
            "pow_msg": pow_msg,
            "pow_sign": pow_sign,
            "geetest": "captcha",
            "lang": "zh",
            "ep": "123",
            "bill": td,
            "sign": td_sign,
            "em": {"ph": 0, "cp": 0, "ek": "11", "wd": 1, "nt": 0, "si": 0, "sc": 0},
            "gee_guard": {
                "bc": 0,
                "bi": 0,
                "bm": 0,
                "bp": 0,
                "bs": 0,
                "bt": 0,
                "cd": 0,
                "ce": 0,
                "cg": 0,
                "cl": 0,
                "cm": 0,
                "cs": 0,
                "cu": 0,
                "dc": 0,
                "de": 0,
                "dm": 0,
                "dp": 0,
                "ds": 0,
                "dt": 0,
                "ec": 0,
                "ee": 0,
                "eg": 0,
                "el": 0,
                "em": 0,
                "es": 0,
                "eu": 0,
                "fc": 0,
                "fe": 0,
                "fg": 0,
                "fl": 0,
                "fm": 0,
                "fs": 0,
                "fu": 0,
            },
            "dQFB": "BoHp",
            **dynamic_lot,
        }

        w, aes_key = GeetestV4Crypto.generate_w(payload_dict)
        return w, payload_dict
