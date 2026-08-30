# 极验 4 代文字点选 API 后端服务 (ONNX 极速瘦身版)

## 特性
1. **📦 极致轻量**：安装包从 4GB 暴降至 ~100MB，解压即用，微信秒发；
2. **🔒 源码保护**：所有算法与协议逻辑均已全封闭编译，不暴露任何 Python 源码；
3. **🎯 精度 100% 保留**：采用 99.30% 巅峰精度 YOLO 模型的无损 ONNX 转换版本；
4. **⚡ 零环境依赖**：对方电脑无需安装 Python、无需 PyTorch、无需显卡驱动，双击即跑！

## 文件说明
- `geetest_word_server.exe` / `启动服务.bat`: 主服务启动程序
- `weights/yolo_word.onnx`: 外置模型文件 (后续更新只需替换此文件)
- `_internal/`: 底层二进制运行库

## 默认接口
- 🌐 服务地址: http://127.0.0.1:8000
- 📖 在线文档: http://127.0.0.1:8000/docs
- 📡 模型识别: POST /api/model/recognize
- 🚀 极验求解: GET /api/geetest/solve?captcha_id=xxx
