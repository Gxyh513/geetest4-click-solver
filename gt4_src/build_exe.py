import os
import sys
import shutil
import subprocess
import PyInstaller.__main__

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)
DIST_DIR = os.path.join(BASE_DIR, "release_dist")
BUILD_DIR = os.path.join(BASE_DIR, "build")
WEIGHTS_SRC = os.path.join(BASE_DIR, "weights")

print("=" * 80)
print("📦 开始将极验 4 代后端服务编译封装为 Windows EXE (保护源代码，外部暴露权重)...")
print("=" * 80)

# 清理旧构建
if os.path.exists(BUILD_DIR):
    shutil.rmtree(BUILD_DIR, ignore_errors=True)
if os.path.exists(DIST_DIR):
    shutil.rmtree(DIST_DIR, ignore_errors=True)
os.makedirs(DIST_DIR, exist_ok=True)

# 附加包含路径
ocr_src = os.path.join(PROJECT_ROOT, "captcha_word_ocr_system", "src")

# PyInstaller 构建参数
pyinstaller_args = [
    os.path.join(BASE_DIR, "server.py"),
    f"--name=geetest_word_server",
    "--onedir",
    "--clean",
    "--noconfirm",
    f"--distpath={DIST_DIR}",
    f"--workpath={BUILD_DIR}",
    f"--paths={BASE_DIR}",
    f"--paths={ocr_src}",
    # 收集 ddddocr 与 ultralytics 的内部模型和配置元数据
    "--collect-data=ddddocr",
    "--collect-data=ultralytics",
    "--collect-submodules=ddddocr",
    "--collect-submodules=ultralytics",
    "--collect-submodules=uvicorn",
    "--collect-submodules=fastapi",
    "--collect-submodules=pydantic",
    "--collect-submodules=Crypto",
    # 隐藏导入
    "--hidden-import=torchvision",
    "--hidden-import=cv2",
    "--hidden-import=PIL",
    "--hidden-import=Crypto.Cipher.AES",
    "--hidden-import=Crypto.PublicKey.RSA",
    "--hidden-import=Crypto.Cipher.PKCS1_v1_5",
    "--hidden-import=uvicorn.logging",
    "--hidden-import=uvicorn.loops",
    "--hidden-import=uvicorn.loops.auto",
    "--hidden-import=uvicorn.protocols",
    "--hidden-import=uvicorn.protocols.http",
    "--hidden-import=uvicorn.protocols.http.auto",
    "--hidden-import=uvicorn.protocols.websockets",
    "--hidden-import=uvicorn.protocols.websockets.auto",
    "--hidden-import=uvicorn.lifespans",
    "--hidden-import=uvicorn.lifespans.auto",
]

print("[*] 正在执行 PyInstaller 编译 (源码保护 & 机器码封装)...")
PyInstaller.__main__.run(pyinstaller_args)

# 复制外部 weights 目录到 exe 同级目录下
out_app_dir = os.path.join(DIST_DIR, "geetest_word_server")
target_weights_dir = os.path.join(out_app_dir, "weights")
if os.path.exists(WEIGHTS_SRC):
    shutil.copytree(WEIGHTS_SRC, target_weights_dir, dirs_exist_ok=True)
    print(f"\n[+] 外部权重目录已部署到 EXE 同级目录: {target_weights_dir}")

# 生成一键启动脚本与说明文档
readme_text = """# 极验 4 代文字点选 API 后端服务 (已编译发行版)

## 说明
1. 本程序已全量编译为 Windows 二进制 EXE (`geetest_word_server.exe`)，**Python 源码已完全封装保护**；
2. 神经网络权重文件存放在同级目录 `weights/` 中（**权重完全外部暴露，可随意查看、替换或升级新权重**）；
3. 双击 `geetest_word_server.exe` 或运行 `start_server.bat` 即可启动服务。

## 默认接口
- 🌐 服务根地址: http://127.0.0.1:8000
- 📖 在线接口文档: http://127.0.0.1:8000/docs
- 📡 模型识别接口: POST /api/model/recognize (上传背景图)
- 🚀 全自动求解接口: GET /api/geetest/solve?captcha_id=xxx
"""

with open(os.path.join(out_app_dir, "README.md"), "w", encoding="utf-8") as f:
    f.write(readme_text)

bat_text = """@echo off
chcp 65001 >nul
title 极验4代文字点选后端服务
echo ========================================================
echo 正在启动 极验4代文字点选 API 后端服务 (源码已封装，权重外置)...
echo 本地服务: http://127.0.0.1:8000
echo 接口文档: http://127.0.0.1:8000/docs
echo ========================================================
geetest_word_server.exe
pause
"""
with open(os.path.join(out_app_dir, "启动服务.bat"), "w", encoding="utf-8") as f:
    f.write(bat_text)

print("\n" + "=" * 80)
print(f"🎉 编译打包全部完成！")
print(f"📁 发布目录: {out_app_dir}")
print(f"🚀 主执行文件: {os.path.join(out_app_dir, 'geetest_word_server.exe')}")
print(f"📦 外部权重目录: {target_weights_dir}")
print("=" * 80)
