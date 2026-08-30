# 🎯 极验 4 代 (Geetest v4) 文字点选验证码智能识别与全流程求解微服务

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-blue.svg" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/FastAPI-0.100%2B-009688.svg" alt="FastAPI">
  <img src="https://img.shields.io/badge/YOLO-v8_ONNX-00FFFF.svg" alt="YOLO ONNX">
  <img src="https://img.shields.io/badge/OpenCV-4.8%2B-5C3EE8.svg" alt="OpenCV">
  <img src="https://img.shields.io/badge/Accuracy-99.30%25-brightgreen.svg" alt="Accuracy 99.30%">
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License MIT">
</p>

本项目是一套针对**极验 4 代（Geetest v4）文字点选验证码**的端到端智能识别、深度学习目标定位、拟人化 2D 贝塞尔曲线轨迹生成与全自动协议校验解决方案。

项目集成了 **99.30% 巅峰精度的轻量化 YOLO ONNX 检测模型**、**多候选四重二值化投票 OCR 引擎**、**FastAPI 本地高性能 RESTful 微服务**、**Tkinter 交互式可视化调试 GUI** 以及 **免 Python 环境的独立打包程序**。

---

## 🌟 核心特性与技术亮点

### 1. 🚀 超轻量极速 YOLO ONNX 目标检测 (`ONNXYoloDetector`)
* **99.30% mAP@50-95 巅峰精度**：精准检测背景图中所有文字候选框与中心点坐标。
* **脱离庞大 PyTorch 依赖**：自研纯 ONNXRuntime C++ 底层推理器与 NMS 算子，模型大小仅 12MB，CPU 单次推理耗时 **< 15ms**。
* **自适应 Letterbox 与空间去重**：智能保持原始宽高比填充，并结合欧氏距离空间 NMS，精准提取最佳 5 个候选字符。

### 2. 🔤 多候选四重去阴影 OCR 字符识别 (`robust_crop_ocr` / `ocr_official_ques_image`)
* **多重二值化候选加权**：针对极验文字复杂艺术体、渐变阴影与背景干扰，融合 **Otsu 大津算法**、**局部自适应高斯**、**TopHat 顶帽形态学去阴影** 与 **HSV 饱和度/明度双阈值过滤**。
* **题目文字先验加权**：结合官方切片 Alpha 透明通道提取的题目文字先验，自动提升匹配权重，字符识别准确率达到行业前列。

### 3. 🖱️ 拟人化 2D 多点贝塞尔曲线轨迹生成 (`GeetestWordTrajectory`)
* **三次贝塞尔曲线物理缓动**：基于物理运动学及余弦缓动函数（Ease-in-out），模拟人类鼠标滑动到每个点选目标的平滑曲线路径。
* **微小扰动与停留微抖动**：在移动轨迹中引入法向微小随机扰动，并在到达点击坐标时模拟人类停顿与微小手部抖动，有效绕过极验行为特征风控。
* **Gzip 压缩与 HMAC 签名**：将轨迹数据序列化后经 **Gzip 压缩** + **Base64 编码**生成 `bill` (`td`)，并结合 `lot_number` 计算 **HMAC-SHA256** 签名 `sign` (`td_sign`)。

### 4. 🔐 完整协议逆向与混合加密体系 (`GeetestWordPayloadBuilder`)
* **AES-128-CBC + RSA (PKCS#1 v1.5) 混合加密**：实现 16 位随机 AES 密钥生成、RSA 256 位公钥加密与明文 AES 加密，精准生成核心 `w` 参数。
* **PoW (Proof of Work) 快速碰撞**：自动解析 `/load` 接口下发的 PoW 难度（bits / datetime / hashfunc），动态快速碰撞出符合要求的 SHA-256 Nonce。
* **动态 Lot 字典算法映射**：逆向还原极验 4 代基于 `lot_number` 切片构建的多层嵌套动态字典混淆结构。
* **坐标标准化映射**：精确实现 (300×200) 原始像素坐标到极验万分比坐标 `round((x/300)*10000)` 的转换。

### 5. 🌐 全功能 FastAPI 本地微服务 (`server.py`)
* **全流程自动求解**：提供 `/api/geetest/solve` 接口，仅需传入 `captcha_id`，即可一键自动完成题目拉取、模型识别、加密组装与 `/verify` 校验，返回可用凭证 `pass_token`。
* **纯模型视觉识别**：提供 `/api/model/recognize` 接口，支持通过文件上传、Base64 或图片 URL 输入背景图与目标文字，直接返回匹配的绝对点选坐标序列。
* **题目渲染接口**：提供 `/api/geetest/load` 接口，输出包含 Base64 背景图与切片图像的数据，便于第三方前端或 GUI 快速接入渲染。

---

## 📁 目录结构

```text
极验4点选/
├── gt4_src/                        # 核心源码目录
│   ├── weights/                    # 深度学习模型权重
│   │   ├── yolo_word.onnx          # YOLO 文字检测 ONNX 权重 (12MB，推荐)
│   │   └── yolo_word.pt            # PyTorch 原始权重
│   ├── captcha_ocr_engine.py       # YOLO ONNX 推理与多候选 OCR 引擎
│   ├── crypto.py                   # AES+RSA 加密、PoW、2D贝塞尔轨迹、动态Lot
│   ├── detector.py                 # 文字检测器调度封装
│   ├── fetcher.py                  # /load 接口请求与图像切片下载
│   ├── verifier.py                 # /verify 接口请求与结果解析
│   ├── server.py                   # FastAPI 本地 RESTful API 求解服务
│   ├── gui.py                      # Tkinter 可视化点选调试 GUI 界面
│   ├── build_exe_lightweight.py    # PyInstaller 轻量打包脚本
│   └── test_server_endpoints.py    # 服务端接口测试用例
│
├── gt4_release/                    # 编译发布运行包 (免环境独立运行)
│   ├── geetest_word_server.exe     # 独立编译的可执行服务端程序
│   ├── weights/yolo_word.onnx      # 外置模型文件
│   ├── 启动服务.bat                 # 一键启动脚本
│   └── README.md                   # 发布包使用说明
│
├── .gitignore                      # Git 忽略配置
├── requirements.txt                # Python 依赖清单
└── README.md                       # 项目主文档
```

---

## 🛠️ 安装与环境配置

### 环境要求
* **操作系统**：Windows 10 / 11 / Windows Server
* **Python 版本**：Python 3.10 及以上

### 依赖安装
```bash
git clone https://github.com/Gxyh513/geetest4-click-solver.git
cd geetest4-click-solver
pip install -r requirements.txt
```

---

## 💡 快速上手

### 方式 1：启动本地 FastAPI 求解服务

```bash
python gt4_src/server.py
```
* **服务默认地址**：`http://127.0.0.1:8000`
* **交互式 Swagger API 文档**：`http://127.0.0.1:8000/docs`

---

### 方式 2：使用 Tkinter 可视化调试 GUI

```bash
python gt4_src/gui.py
```
* 支持输入目标网站 `captcha_id`。
* 自动拉取题目切片并 OCR 识别文字，在背景图上直观标注 5 个字符边框与点选序号顺序。
* 支持一键提交 `/verify` 校验并实时展示耗时与返回凭证。

---

### 方式 3：使用免安装发布包

进入 `gt4_release` 目录：
1. 双击运行 **`启动服务.bat`** 或 **`geetest_word_server.exe`**。
2. 浏览器打开 `http://127.0.0.1:8000/docs` 即可开始测试。

---

## 📡 接口调用规范 (API Reference)

### 1. 全自动点选求解 (`/api/geetest/solve`)

一键输入 `captcha_id`，全自动完成拉取、识图定位与校验。

* **请求方式**：`GET` 或 `POST`
* **接口路径**：`/api/geetest/solve`

#### GET 请求示例：
```bash
curl "http://127.0.0.1:8000/api/geetest/solve?captcha_id=54088bb07d2df3c46b79f80300b0abbe"
```

#### Python 客户端调用代码：
```python
import requests

SERVER_URL = "http://127.0.0.1:8000"
captcha_id = "54088bb07d2df3c46b79f80300b0abbe"

res = requests.get(f"{SERVER_URL}/api/geetest/solve", params={"captcha_id": captcha_id}).json()

if res.get("code") == 200:
    data = res["data"]
    print("✅ 点选验证成功！")
    print(f"题目文字   : {data['target_words']}")
    print(f"点选坐标   : {data['click_coords']}")
    print(f"pass_token : {data['pass_token']}")
    print(f"gen_time   : {data['gen_time']}")
    print(f"总耗时     : {data['cost_ms']} ms")
else:
    print(f"❌ 验证失败: {res.get('msg')}")
```

#### 成功响应示例 (JSON)：
```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "success": true,
    "captcha_id": "54088bb07d2df3c46b79f80300b0abbe",
    "result": "match",
    "lot_number": "9d900693a1f14849aeb0a25697669dcf",
    "pass_token": "7299f061f0da7c0d0246a48970921db3832c32cf97b1a1ddfbe0fdb736566d51",
    "captcha_output": "P24t0b8tW-58U...",
    "gen_time": "1724982632",
    "target_words": ["凉", "糍", "粑"],
    "click_coords": [[142, 85], [210, 134], [78, 160]],
    "bg_url": "https://static.geetest.com/captcha_v4/...",
    "cost_ms": 235.18
  }
}
```

---

### 2. 纯模型视觉识别与坐标提取 (`/api/model/recognize`)

传入本地背景图或 URL，返回背景图中检测到的 5 个汉字及目标文字对应的点击绝对坐标。

* **请求方式**：`POST`
* **接口路径**：`/api/model/recognize`

#### POST JSON 请求示例：
```bash
curl -X POST "http://127.0.0.1:8000/api/model/recognize" \
     -H "Content-Type: application/json" \
     -d '{
       "bg_image_url": "https://example.com/captcha_bg.jpg",
       "target_text": "凉糍粑"
     }'
```

---

## ⚠️ 免责声明 (Disclaimer)

1. 本项目所提供的代码与逆向分析技术仅供 **网络安全研究、反爬虫对抗测试及学术交流** 使用。
2. 请勿将本项目用于任何非法活动或破坏第三方网络服务正常运营的行为。
3. 使用本项目所产生的一切后果由使用者自行承担，作者不承担任何法律责任。

---

## 📄 开源许可证

本项目基于 [MIT License](LICENSE) 协议开源。
