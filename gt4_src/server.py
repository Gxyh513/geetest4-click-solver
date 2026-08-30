import os
import sys
import time
import io
import base64
import json
import urllib.parse
from typing import List, Tuple, Dict, Optional, Union
import cv2
import numpy as np
from PIL import Image
import requests
import uvicorn
from fastapi import FastAPI, File, UploadFile, Form, Query, Body, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# 注入项目路径
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from fetcher import GeetestWordFetcher
from verifier import GeetestWordVerifier
from detector import GeetestWordDetector
from captcha_ocr_engine import CaptchaWordRecognizer, ocr_official_ques_image

# 初始化 FastAPI 应用
app = FastAPI(
    title="极验 4 代文字点选智能识别与验证一体化后端服务",
    description="支持纯模型背景图识别、目标匹配与点选坐标提取，以及基于 CaptchaID 的全流程自动拉取、识别与校验服务 (支持 GET / POST)",
    version="2.0.0",
)

# 允许跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局单例引擎实例
print("[*] 正在加载 YOLO 目标检测模型与 OCR 引擎...", flush=True)
global_detector = GeetestWordDetector()
global_fetcher = GeetestWordFetcher()
global_verifier = GeetestWordVerifier()
print("[+] 模型与核心引擎加载就绪！", flush=True)


# ==============================================================================
# 数据请求模型定义 (Pydantic Models)
# ==============================================================================

class ModelRecognizeJsonRequest(BaseModel):
    bg_image_base64: Optional[str] = Field(None, description="背景图 Base64 编码 (与 bg_image_url 二选一)")
    bg_image_url: Optional[str] = Field(None, description="背景图 URL 链接 (与 bg_image_base64 二选一)")
    target_words: Optional[List[str]] = Field(None, description="题目目标文字序列，例如 ['凉', '糍', '粑']")
    target_text: Optional[str] = Field(None, description="题目目标字符串，例如 '凉糍粑'")


class GeetestSolveJsonRequest(BaseModel):
    captcha_id: Optional[str] = Field(
        GeetestWordFetcher.DEFAULT_CAPTCHA_ID,
        description="极验 4 代 Captcha ID"
    )


# ==============================================================================
# 辅助函数
# ==============================================================================

def load_image_from_bytes_or_base64_or_url(
    file_bytes: Optional[bytes] = None,
    b64_str: Optional[str] = None,
    url_str: Optional[str] = None,
) -> Image.Image:
    """统一将文件字节流、Base64 或网络 URL 加载为 PIL.Image 对象"""
    if file_bytes:
        return Image.open(io.BytesIO(file_bytes)).convert("RGB")
    if b64_str:
        if "," in b64_str:
            b64_str = b64_str.split(",", 1)[1]
        decoded = base64.b64decode(b64_str)
        return Image.open(io.BytesIO(decoded)).convert("RGB")
    if url_str:
        resp = requests.get(url_str, timeout=10)
        resp.raise_for_status()
        return Image.open(io.BytesIO(resp.content)).convert("RGB")
    raise HTTPException(status_code=400, detail="必须提供有效的背景图 (文件上传、Base64 或 URL)！")


# ==============================================================================
# 接口 1: 纯模型识别服务 (支持 GET 与 POST，可直接应用于 GUI)
# ==============================================================================

@app.post("/api/model/recognize", summary="[POST] 模型背景图文字检测与识别 (支持文件/Base64/URL)")
async def api_model_recognize_post(
    bg_file: Optional[UploadFile] = File(None, description="背景图文件上传"),
    bg_base64: Optional[str] = Form(None, description="背景图 Base64 编码 (Form 表单)"),
    bg_url: Optional[str] = Form(None, description="背景图 URL 链接 (Form 表单)"),
    target_text: Optional[str] = Form(None, description="提示文字 (如 '凉糍粑' 或 '凉,糍,粑')"),
    json_data: Optional[ModelRecognizeJsonRequest] = Body(None, description="JSON 请求体"),
):
    """
    【POST 接口】上传背景图并调用神经网络模型：
    - 自动定位背景图中的 5 个汉字；
    - 执行 OCR 去阴影字符识别；
    - 若传入目标题目文字，按顺序返回对齐点选坐标列表 (供 GUI/脚本直接点击)。
    """
    t0 = time.time()

    # 提取参数
    file_bytes = await bg_file.read() if bg_file else None
    b64_val = bg_base64 or (json_data.bg_image_base64 if json_data else None)
    url_val = bg_url or (json_data.bg_image_url if json_data else None)
    
    # 题目文字解析
    targets = []
    if json_data and json_data.target_words:
        targets = json_data.target_words
    elif json_data and json_data.target_text:
        targets = [c for c in json_data.target_text.replace(",", "").replace(" ", "").strip() if c]
    elif target_text:
        targets = [c for c in target_text.replace(",", "").replace(" ", "").strip() if c]

    pil_img = load_image_from_bytes_or_base64_or_url(file_bytes, b64_val, url_val)
    im_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    # 模型推理
    res = global_detector.engine.recognize(
        bg_image=im_bgr,
        target_text=targets if targets else None,
    )

    matches = res.get("matches", [])
    click_coords = [[m["center"][0], m["center"][1]] for m in matches]
    cost_ms = round((time.time() - t0) * 1000, 2)

    return {
        "code": 200,
        "msg": "success",
        "data": {
            "characters": res.get("characters", []),
            "target_text": res.get("target_text", []),
            "matches": matches,
            "click_coords": click_coords,
            "cost_ms": cost_ms,
        },
    }


@app.get("/api/model/recognize", summary="[GET] 模型背景图文字检测与识别 (通过 URL 传参)")
def api_model_recognize_get(
    bg_url: str = Query(..., description="背景图 URL 地址"),
    target_text: Optional[str] = Query(None, description="提示文字 (如 '凉糍粑' 或 '凉,糍,粑')"),
):
    """
    【GET 接口】通过 URL 传递背景图链接，调用模型识别返回检测坐标。
    """
    t0 = time.time()
    targets = [c for c in target_text.replace(",", "").replace(" ", "").strip() if c] if target_text else []
    pil_img = load_image_from_bytes_or_base64_or_url(url_str=bg_url)
    im_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

    res = global_detector.engine.recognize(
        bg_image=im_bgr,
        target_text=targets if targets else None,
    )
    matches = res.get("matches", [])
    click_coords = [[m["center"][0], m["center"][1]] for m in matches]
    cost_ms = round((time.time() - t0) * 1000, 2)

    return {
        "code": 200,
        "msg": "success",
        "data": {
            "characters": res.get("characters", []),
            "target_text": res.get("target_text", []),
            "matches": matches,
            "click_coords": click_coords,
            "cost_ms": cost_ms,
        },
    }


# ==============================================================================
# 接口 2: 基于 GUI 全流程的极验文字点选求解服务 (拉取 -> 识别 -> 校验一键闭环)
# ==============================================================================

def _solve_geetest_flow(captcha_id: str) -> Dict:
    """执行极验 4 代文字点选全自动求解闭环流程"""
    t0 = time.time()
    cid = captcha_id.strip() or GeetestWordFetcher.DEFAULT_CAPTCHA_ID

    # 1. 抓取题目元数据与切片图像
    load_data, bg_img, ques_imgs = global_fetcher.fetch_challenge(cid)
    lot_number = load_data.get("lot_number", "--")

    # 2. 识别题目文字并计算背景图点选坐标
    recognized_prompt_words = []
    for q_img in ques_imgs:
        try:
            _, c_zh = ocr_official_ques_image(q_img, global_detector.engine.ocr)
            recognized_prompt_words.append(c_zh if c_zh else "?")
        except Exception:
            recognized_prompt_words.append("?")

    coords = global_detector.detect_word_coordinates(bg_img, ques_imgs)

    # 3. 提交 /verify 校验
    verify_res = global_verifier.verify(
        captcha_id=cid,
        load_data=load_data,
        click_points=coords,
    )

    resp_obj = verify_res.get("response", {})
    status = resp_obj.get("status")
    data = resp_obj.get("data", {})
    result = data.get("result")
    is_success = (status == "success" and result in ("success", "match"))
    cost_ms = round((time.time() - t0) * 1000, 2)

    return {
        "success": is_success,
        "captcha_id": cid,
        "result": result or status,
        "lot_number": data.get("lot_number", lot_number),
        "pass_token": data.get("pass_token", ""),
        "captcha_output": data.get("captcha_output", ""),
        "gen_time": data.get("gen_time", ""),
        "target_words": recognized_prompt_words,
        "click_coords": coords,
        "bg_url": f"{GeetestWordFetcher.STATIC_BASE_URL}/{load_data.get('imgs', '').lstrip('/')}",
        "raw_response": resp_obj,
        "cost_ms": cost_ms,
    }


@app.post("/api/geetest/solve", summary="[POST] 极验文字点选全自动求解 (传入 captcha_id)")
async def api_geetest_solve_post(
    captcha_id: Optional[str] = Form(None, description="Captcha ID (Form 表单)"),
    json_data: Optional[GeetestSolveJsonRequest] = Body(None, description="JSON 请求体"),
):
    """
    【POST 接口】传入 CaptchaID，自动执行：
    1. 拉取官方题目与背景图；
    2. 视觉定位与题目文字智能匹配；
    3. 生成拟人轨迹与加密参数提交校验；
    4. 返回 pass_token 与校验凭据。
    """
    cid = captcha_id or (json_data.captcha_id if json_data else None) or GeetestWordFetcher.DEFAULT_CAPTCHA_ID
    res = _solve_geetest_flow(cid)
    return {
        "code": 200 if res["success"] else 400,
        "msg": "success" if res["success"] else "verify_failed",
        "data": res,
    }


@app.get("/api/geetest/solve", summary="[GET] 极验文字点选全自动求解 (Query 传入 captcha_id)")
def api_geetest_solve_get(
    captcha_id: str = Query(GeetestWordFetcher.DEFAULT_CAPTCHA_ID, description="极验 Captcha ID"),
):
    """
    【GET 接口】通过 Query 传入 CaptchaID，一键自动拉取、识别并提交校验返回 pass_token。
    """
    res = _solve_geetest_flow(captcha_id)
    return {
        "code": 200 if res["success"] else 400,
        "msg": "success" if res["success"] else "verify_failed",
        "data": res,
    }


# ==============================================================================
# 接口 3: 仅获取题目与模型识别结果 (供外部 GUI 直接渲染)
# ==============================================================================

@app.get("/api/geetest/load", summary="[GET] 拉取题目并返回背景图 Base64 与识别坐标 (供 GUI 渲染)")
def api_geetest_load_get(
    captcha_id: str = Query(GeetestWordFetcher.DEFAULT_CAPTCHA_ID, description="极验 Captcha ID"),
):
    """
    【GET 接口】拉取新题目，返回题目切片 Base64、背景图 Base64、识别文字与匹配坐标。
    """
    t0 = time.time()
    cid = captcha_id.strip() or GeetestWordFetcher.DEFAULT_CAPTCHA_ID
    load_data, bg_img, ques_imgs = global_fetcher.fetch_challenge(cid)

    # 背景图转 Base64
    bg_buf = io.BytesIO()
    bg_img.convert("RGB").save(bg_buf, format="JPEG", quality=95)
    bg_base64 = base64.b64encode(bg_buf.getvalue()).decode("utf-8")

    # 题目切片与 OCR
    ques_list = []
    target_words = []
    for idx, q_img in enumerate(ques_imgs):
        buf = io.BytesIO()
        q_img.save(buf, format="PNG")
        q_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
        _, char_zh = ocr_official_ques_image(q_img, global_detector.engine.ocr)
        target_words.append(char_zh if char_zh else f"字_{idx+1}")
        ques_list.append({
            "index": idx + 1,
            "text": char_zh if char_zh else "?",
            "image_base64": f"data:image/png;base64,{q_b64}",
        })

    # 模型计算点选坐标
    coords = global_detector.detect_word_coordinates(bg_img, ques_imgs)
    cost_ms = round((time.time() - t0) * 1000, 2)

    return {
        "code": 200,
        "msg": "success",
        "data": {
            "captcha_id": cid,
            "lot_number": load_data.get("lot_number"),
            "target_words": target_words,
            "questions": ques_list,
            "bg_image_base64": f"data:image/jpeg;base64,{bg_base64}",
            "click_coords": coords,
            "load_data": load_data,
            "cost_ms": cost_ms,
        },
    }


# ==============================================================================
# 服务健康检查与首页
# ==============================================================================

@app.get("/", summary="服务根路径与状态")
def root_index():
    return {
        "service": "Geetest 4 Word-Click Captcha Solver API",
        "status": "online",
        "model_accuracy": "99.30% mAP@50-95",
        "docs_url": "/docs",
        "endpoints": {
            "model_recognize": {
                "post": "/api/model/recognize (上传背景图文件/Base64/URL，返回文字与坐标)",
                "get": "/api/model/recognize?bg_url=xxx&target_text=xxx",
            },
            "geetest_solver": {
                "post": "/api/geetest/solve (传入 captcha_id，返回 pass_token 与校验凭据)",
                "get": "/api/geetest/solve?captcha_id=xxx",
            },
            "geetest_load": {
                "get": "/api/geetest/load?captcha_id=xxx (获取题目、Base64图与识别坐标，供GUI渲染)",
            },
        },
    }


def main():
    port = int(os.environ.get("PORT", 8000))
    print("=" * 80)
    print(f"🚀 极验文字点选 API 后端服务启动中...")
    print(f"📍 本地服务地址: http://127.0.0.1:{port}")
    print(f"📖 交互式 API 文档: http://127.0.0.1:{port}/docs")
    print("=" * 80)
    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
