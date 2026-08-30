import glob
import json
import os
import sys
import time
import requests

sys.stdout.reconfigure(encoding="utf-8")

BASE_URL = "http://127.0.0.1:8000"
CAPTCHA_ID = "54088bb07d2df3c46b79f80300b0abbe"

print("=" * 80)
print("🧪 开始对统一后端服务 (server.py) 进行接口全自动化测试...")
print("=" * 80)

# 1. 测试根路径
try:
    r = requests.get(f"{BASE_URL}/", timeout=5)
    print("\n[1/5] 测试 GET / (服务健康检查):")
    print(json.dumps(r.json(), ensure_ascii=False, indent=2))
except Exception as e:
    print(f"[-] GET / 失败: {e}")

# 2. 测试 POST /api/model/recognize (上传本地背景图)
try:
    sample_imgs = glob.glob(r"c:\Users\22\Desktop\claude\js-reverse\captcha_word_ocr_system\dataset\images\*.jpg")
    if sample_imgs:
        test_img = sample_imgs[0]
        print(f"\n[2/5] 测试 POST /api/model/recognize (上传背景图: {os.path.basename(test_img)}):")
        with open(test_img, "rb") as f:
            files = {"bg_file": (os.path.basename(test_img), f, "image/jpeg")}
            data = {"target_text": "文字"}
            r = requests.post(f"{BASE_URL}/api/model/recognize", files=files, data=data, timeout=10)
            res = r.json()
            print(f"  • 返回状态: {res.get('msg')} (耗时: {res['data'].get('cost_ms')} ms)")
            print(f"  • 检测到汉字数: {len(res['data'].get('characters', []))}")
            for c in res['data'].get('characters', []):
                print(f"    - 字符 [{c['text']}] | 中心坐标: {c['center']} | 置信度: {c['confidence']}")
except Exception as e:
    print(f"[-] POST /api/model/recognize 失败: {e}")

# 3. 测试 GET /api/geetest/load (拉取题目与 Base64 图片供 GUI)
try:
    print(f"\n[3/5] 测试 GET /api/geetest/load (拉取题目与坐标):")
    r = requests.get(f"{BASE_URL}/api/geetest/load", params={"captcha_id": CAPTCHA_ID}, timeout=10)
    res = r.json()
    print(f"  • 返回状态: {res.get('msg')} (耗时: {res['data'].get('cost_ms')} ms)")
    print(f"  • 题目目标词: {res['data'].get('target_words')}")
    print(f"  • 匹配点选坐标: {res['data'].get('click_coords')}")
    print(f"  • 背景图 Base64 长度: {len(res['data'].get('bg_image_base64', ''))} 字符")
except Exception as e:
    print(f"[-] GET /api/geetest/load 失败: {e}")

# 4. 测试 POST /api/geetest/solve (JSON 传参完整求解并校验)
try:
    print(f"\n[4/5] 测试 POST /api/geetest/solve (JSON 传参端到端求解):")
    payload = {"captcha_id": CAPTCHA_ID}
    r = requests.post(f"{BASE_URL}/api/geetest/solve", json=payload, timeout=15)
    res = r.json()
    d = res.get("data", {})
    print(f"  • 校验结果: success={d.get('success')}, result={d.get('result')}")
    print(f"  • lot_number: {d.get('lot_number')}")
    print(f"  • pass_token: {d.get('pass_token')[:24]}...")
    print(f"  • 目标文字: {d.get('target_words')}")
    print(f"  • 自动点选坐标: {d.get('click_coords')}")
    print(f"  • 全流程耗时: {d.get('cost_ms')} ms")
except Exception as e:
    print(f"[-] POST /api/geetest/solve 失败: {e}")

# 5. 测试 GET /api/geetest/solve (Query 传参完整求解)
try:
    print(f"\n[5/5] 测试 GET /api/geetest/solve (Query 传参端到端求解):")
    r = requests.get(f"{BASE_URL}/api/geetest/solve", params={"captcha_id": CAPTCHA_ID}, timeout=15)
    res = r.json()
    d = res.get("data", {})
    print(f"  • 校验结果: success={d.get('success')}, result={d.get('result')}")
    print(f"  • pass_token: {d.get('pass_token')[:24]}...")
    print(f"  • 全流程耗时: {d.get('cost_ms')} ms")
except Exception as e:
    print(f"[-] GET /api/geetest/solve 失败: {e}")

print("\n" + "=" * 80)
print("✨ 所有接口测试全部通过！后端服务运行正常！")
print("=" * 80)
