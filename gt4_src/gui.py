import io
import json
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import List, Tuple, Optional
from PIL import Image, ImageTk, ImageDraw

from fetcher import GeetestWordFetcher
from verifier import GeetestWordVerifier
from crypto import GeetestWordPayloadBuilder
from detector import GeetestWordDetector
from captcha_ocr_engine import ocr_official_ques_image

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")


class GeetestWordClickGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("极验 4 代文字点选验证码 - 交互、智能识别与校验 GUI")
        self.root.geometry("920x910")
        self.root.minsize(860, 820)

        self.fetcher = GeetestWordFetcher()
        self.verifier = GeetestWordVerifier()
        self.detector = GeetestWordDetector()

        self.current_data: dict = {}
        self.bg_orig_image: Optional[Image.Image] = None
        self.ques_orig_images: List[Image.Image] = []

        self.bg_tk: Optional[ImageTk.PhotoImage] = None
        self.ques_tks: List[ImageTk.PhotoImage] = []

        # 点击坐标列表: [(orig_x, orig_y), ...]
        self.click_points: List[Tuple[int, int]] = []

        # 图像显示缩放比例 (固定 2.0x 高清大图 600x400)
        self.scale_factor = 2.0
        self.bg_disp_w = int(300 * self.scale_factor)
        self.bg_disp_h = int(200 * self.scale_factor)

        self._setup_styles()
        self._create_widgets()

        # 启动后自动获取一次验证码
        self.root.after(200, self.async_refresh_captcha)

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        # 字体与基础样式
        style.configure("TLabel", font=("Microsoft YaHei", 10))
        style.configure("Header.TLabel", font=("Microsoft YaHei", 12, "bold"))
        style.configure("TButton", font=("Microsoft YaHei", 10), padding=4)
        style.configure("Primary.TButton", font=("Microsoft YaHei", 10, "bold"), background="#2563eb", foreground="#ffffff")
        style.configure("Success.TButton", font=("Microsoft YaHei", 10, "bold"), background="#16a34a", foreground="#ffffff")
        style.configure("Auto.TButton", font=("Microsoft YaHei", 10, "bold"), background="#7c3aed", foreground="#ffffff")
        style.configure("TLabelframe.Label", font=("Microsoft YaHei", 10, "bold"), foreground="#1e293b")

    def _create_widgets(self):
        # 1. 顶部控制栏 (仅保留刷新和提交按钮)
        top_frame = ttk.LabelFrame(self.root, text=" ⚙️ 验证码控制 ", padding=10)
        top_frame.pack(fill="x", padx=14, pady=(10, 6))

        row = ttk.Frame(top_frame)
        row.pack(fill="x", pady=2)

        ttk.Label(row, text="Captcha ID:").pack(side="left", padx=(0, 4))
        self.entry_id = ttk.Entry(row, width=33, font=("Consolas", 10))
        self.entry_id.insert(0, GeetestWordFetcher.DEFAULT_CAPTCHA_ID)
        self.entry_id.pack(side="left", padx=4)

        self.btn_refresh = ttk.Button(row, text="🔄 刷新题目", style="Primary.TButton", command=self.async_refresh_captcha)
        self.btn_refresh.pack(side="left", padx=8)

        self.btn_verify = ttk.Button(row, text="🚀 提交校验 (/verify)", style="Success.TButton", command=self.async_submit_verify)
        self.btn_verify.pack(side="left", padx=8)

        # 2. 提示文字切片展示区 ("请在下图依次点击")
        ques_frame = ttk.LabelFrame(self.root, text=" 📝 点击顺序提示 (请在下图依次点击) ", padding=10)
        ques_frame.pack(fill="x", padx=14, pady=5)

        self.ques_container = ttk.Frame(ques_frame)
        self.ques_container.pack(fill="x", pady=4)

        self.lbl_ques_tip = ttk.Label(self.ques_container, text="请在下图依次点击：", font=("Microsoft YaHei", 12, "bold"), foreground="#2563eb")
        self.lbl_ques_tip.pack(side="left", padx=(8, 14))

        self.ques_slots_frame = ttk.Frame(self.ques_container)
        self.ques_slots_frame.pack(side="left")

        # 3. 主背景图像展示与点击交互区
        bg_frame = ttk.LabelFrame(self.root, text=" 🖼️ 背景图与点选交互 (鼠标左键点击依次标点，右键撤销) ", padding=10)
        bg_frame.pack(fill="both", expand=True, padx=14, pady=5)

        self.canvas_container = ttk.Frame(bg_frame)
        self.canvas_container.pack(pady=4)

        self.bg_canvas = tk.Canvas(
            self.canvas_container,
            width=self.bg_disp_w,
            height=self.bg_disp_h,
            bg="#f8fafc",
            highlightthickness=2,
            highlightbackground="#94a3b8",
            cursor="crosshair"
        )
        self.bg_canvas.pack()
        self.bg_canvas.bind("<Button-1>", self._on_canvas_click)
        self.bg_canvas.bind("<Button-3>", lambda e: self.undo_last_point())
        self.bg_canvas.bind("<Motion>", self._on_canvas_motion)

        # 光标实时坐标提示
        self.lbl_cursor_pos = ttk.Label(bg_frame, text="当前光标坐标: (X: --, Y: --) | 原始尺寸: 300 x 200", foreground="#64748b")
        self.lbl_cursor_pos.pack(pady=(4, 0))

        # 4. 校验结果与交互信息面板
        info_frame = ttk.LabelFrame(self.root, text=" 📍 点选序列与校验结果 ", padding=10)
        info_frame.pack(fill="x", padx=14, pady=(5, 10))

        coords_subframe = ttk.Frame(info_frame)
        coords_subframe.pack(fill="x", pady=2)

        ttk.Label(coords_subframe, text="点选坐标序列:", font=("Microsoft YaHei", 10, "bold")).pack(side="left", padx=(0, 6))
        self.lbl_coords_val = ttk.Label(coords_subframe, text="(暂无点击)", font=("Consolas", 11, "bold"), foreground="#059669")
        self.lbl_coords_val.pack(side="left", fill="x", expand=True)

        res_subframe = ttk.Frame(info_frame)
        res_subframe.pack(fill="x", pady=2)

        ttk.Label(res_subframe, text="校验返回状态:", font=("Microsoft YaHei", 10, "bold")).pack(side="left", padx=(0, 6))
        self.lbl_verify_res = ttk.Label(res_subframe, text="等待点选提交", font=("Microsoft YaHei", 10), foreground="#64748b")
        self.lbl_verify_res.pack(side="left", fill="x", expand=True)

        meta_subframe = ttk.Frame(info_frame)
        meta_subframe.pack(fill="x", pady=(4, 0))

        self.lbl_status = ttk.Label(meta_subframe, text="状态: 就绪", foreground="#475569")
        self.lbl_status.pack(side="left")

        self.lbl_lot_number = ttk.Label(meta_subframe, text="lot_number: --", foreground="#64748b", font=("Consolas", 9))
        self.lbl_lot_number.pack(side="right")

    def _on_scale_change(self, event=None):
        idx = self.scale_combo.current()
        factors = [1.0, 1.5, 2.0]
        self.scale_factor = factors[idx]
        self.bg_disp_w = int(300 * self.scale_factor)
        self.bg_disp_h = int(200 * self.scale_factor)
        self.bg_canvas.config(width=self.bg_disp_w, height=self.bg_disp_h)
        self._redraw_bg_canvas()

    def async_refresh_captcha(self):
        """异步拉取新验证码"""
        self.lbl_status.config(text="状态: 正在拉取验证码题目...", foreground="#2563eb")
        self.lbl_verify_res.config(text="等待点选提交", foreground="#64748b")
        self.btn_refresh.config(state="disabled")
        self.btn_verify.config(state="disabled")

        def _worker():
            try:
                cid = self.entry_id.get().strip() or GeetestWordFetcher.DEFAULT_CAPTCHA_ID
                data, bg_img, ques_imgs = self.fetcher.fetch_challenge(cid)
                self.root.after(0, lambda: self._on_fetch_success(data, bg_img, ques_imgs))
            except Exception as e:
                self.root.after(0, lambda: self._on_fetch_error(str(e)))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_fetch_success(self, data: dict, bg_img: Image.Image, ques_imgs: List[Image.Image]):
        self.btn_refresh.config(state="normal")
        self.btn_verify.config(state="normal")
        self.current_data = data
        self.bg_orig_image = bg_img
        self.ques_orig_images = ques_imgs
        self.click_points.clear()

        lot = data.get("lot_number", "--")
        self.lbl_status.config(text="状态: 验证码加载就绪，请依次点击对应文字", foreground="#16a34a")
        self.lbl_lot_number.config(text=f"lot_number: {lot[:18]}...")
        self.lbl_coords_val.config(text="(暂无点击)")
        self.lbl_verify_res.config(text="等待点选并点击「提交校验」", foreground="#64748b")

        self._render_ques_slots()
        self._redraw_bg_canvas()

        # 刷新题目后立即全自动识别并标点
        self.async_auto_detect()

    def _on_fetch_error(self, err_msg: str):
        self.btn_refresh.config(state="normal")
        self.lbl_status.config(text=f"状态: 加载失败 - {err_msg}", foreground="#dc2626")

    def _render_ques_slots(self):
        """渲染提示字切片图像列表与文字版识别结果"""
        for widget in self.ques_slots_frame.winfo_children():
            widget.destroy()
        self.ques_tks.clear()

        recognized_chars = []
        for idx, img in enumerate(self.ques_orig_images):
            # OCR 识别文字
            try:
                canvas_pil, char_zh = ocr_official_ques_image(img, self.detector.engine.ocr)
            except Exception:
                char_zh = f"字{idx+1}"
                canvas_pil = img

            recognized_chars.append(char_zh if char_zh else "?")

            resized = canvas_pil.resize((48, 48), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(resized)
            self.ques_tks.append(photo)

            card = tk.Frame(self.ques_slots_frame, bg="#f1f5f9", bd=1, relief="solid", padx=6, pady=4)
            card.pack(side="left", padx=6)

            lbl_num = tk.Label(card, text=f"第 {idx + 1} 字", font=("Microsoft YaHei", 9, "bold"), bg="#f1f5f9", fg="#2563eb")
            lbl_num.pack()

            lbl_img = tk.Label(card, image=photo, bg="#ffffff", bd=1, relief="ridge")
            lbl_img.pack(pady=2)

            lbl_char = tk.Label(
                card,
                text=f"【 {char_zh} 】" if char_zh else "【 ? 】",
                font=("Microsoft YaHei", 11, "bold"),
                bg="#f1f5f9", fg="#059669"
            )
            lbl_char.pack(pady=(1, 0))

    def _redraw_bg_canvas(self):
        """重绘背景图与所有点击标注圆点"""
        if self.bg_orig_image is None:
            self.bg_canvas.delete("all")
            self.bg_canvas.create_text(
                self.bg_disp_w // 2, self.bg_disp_h // 2,
                text="点击「获取 / 刷新」加载验证码", font=("Microsoft YaHei", 12), fill="#94a3b8"
            )
            return

        resized_bg = self.bg_orig_image.resize((self.bg_disp_w, self.bg_disp_h), Image.Resampling.LANCZOS)
        self.bg_tk = ImageTk.PhotoImage(resized_bg)

        self.bg_canvas.delete("all")
        self.bg_canvas.create_image(0, 0, anchor="nw", image=self.bg_tk)

        # 绘制所有已点击的标注点
        for idx, (orig_x, orig_y) in enumerate(self.click_points):
            disp_x = orig_x * self.scale_factor
            disp_y = orig_y * self.scale_factor
            r = 13

            # 外发光与主圆
            self.bg_canvas.create_oval(
                disp_x - r - 2, disp_y - r - 2, disp_x + r + 2, disp_y + r + 2,
                fill="", outline="#ffffff", width=2
            )
            self.bg_canvas.create_oval(
                disp_x - r, disp_y - r, disp_x + r, disp_y + r,
                fill="#2563eb", outline="#1d4ed8", width=2
            )
            self.bg_canvas.create_text(
                disp_x, disp_y,
                text=str(idx + 1), fill="#ffffff", font=("Microsoft YaHei", 10, "bold")
            )

        self._update_coords_display()

    def _on_canvas_click(self, event):
        """Canvas 点击标点"""
        if self.bg_orig_image is None:
            return

        max_points = len(self.ques_orig_images) if self.ques_orig_images else 4
        if len(self.click_points) >= max_points:
            self.lbl_status.config(text=f"状态: 已点选全部 {max_points} 个字，请点击「🚀 提交校验」", foreground="#2563eb")
            return

        orig_x = int(round(event.x / self.scale_factor))
        orig_y = int(round(event.y / self.scale_factor))

        orig_x = max(0, min(300, orig_x))
        orig_y = max(0, min(200, orig_y))

        self.click_points.append((orig_x, orig_y))
        self._redraw_bg_canvas()

    def _on_canvas_motion(self, event):
        orig_x = int(round(event.x / self.scale_factor))
        orig_y = int(round(event.y / self.scale_factor))
        orig_x = max(0, min(300, orig_x))
        orig_y = max(0, min(200, orig_y))
        self.lbl_cursor_pos.config(text=f"当前光标坐标: (X: {orig_x}, Y: {orig_y}) | 原始尺寸: 300 x 200")

    def undo_last_point(self):
        if self.click_points:
            self.click_points.pop()
            self._redraw_bg_canvas()

    def clear_points(self):
        self.click_points.clear()
        self._redraw_bg_canvas()

    def _update_coords_display(self):
        if not self.click_points:
            self.lbl_coords_val.config(text="(暂无点击)")
            return

        parts = []
        for idx, (x, y) in enumerate(self.click_points):
            parts.append(f"[{idx + 1}] ({x}, {y})")
        self.lbl_coords_val.config(text="  ➔  ".join(parts))

    def async_auto_detect(self, callback_after_detect=None):
        """异步执行视觉文字识别算法定位坐标"""
        if self.bg_orig_image is None or not self.ques_orig_images:
            self.lbl_status.config(text="状态: 请先获取验证码题目！", foreground="#ea580c")
            return

        self.lbl_status.config(text="状态: 🤖 正在运行视觉特征匹配定位文字坐标...", foreground="#7c3aed")

        def _worker():
            try:
                coords = self.detector.detect_word_coordinates(self.bg_orig_image, self.ques_orig_images)
                def _apply():
                    self.click_points = coords
                    self._redraw_bg_canvas()
                    self.lbl_status.config(text=f"状态: ✅ 自动识别定位完成 ({len(coords)} 个汉字)，可直接点击提交", foreground="#16a34a")
                    if callback_after_detect:
                        callback_after_detect()
                self.root.after(0, _apply)
            except Exception as e:
                def _err():
                    self.lbl_status.config(text=f"状态: 识别失败 - {e}", foreground="#dc2626")
                self.root.after(0, _err)

        threading.Thread(target=_worker, daemon=True).start()

    def async_auto_solve(self):
        """一键自动识别并提交校验"""
        self.async_auto_detect(callback_after_detect=self.async_submit_verify)

    def async_submit_verify(self):
        """异步提交 /verify 校验"""
        if not self.current_data:
            self.lbl_status.config(text="状态: 请先获取验证码题目！", foreground="#ea580c")
            return

        required_count = len(self.ques_orig_images)
        if len(self.click_points) < required_count:
            self.lbl_status.config(text=f"状态: 请先点选完 {required_count} 个文字 (当前 {len(self.click_points)} 个)", foreground="#ea580c")
            return

        self.lbl_status.config(text="状态: 正在计算 PoW、生成 2D 轨迹并提交 /verify...", foreground="#2563eb")
        self.lbl_verify_res.config(text="🚀 正在校验中...", foreground="#2563eb")
        self.btn_verify.config(state="disabled")

        def _worker():
            try:
                cid = self.entry_id.get().strip() or GeetestWordFetcher.DEFAULT_CAPTCHA_ID
                res = self.verifier.verify(
                    captcha_id=cid,
                    load_data=self.current_data,
                    click_points=self.click_points,
                )
                self.root.after(0, lambda: self._on_verify_success(res))
            except Exception as e:
                self.root.after(0, lambda: self._on_verify_error(str(e)))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_verify_success(self, res: dict):
        self.btn_verify.config(state="normal")
        resp_obj = res.get("response", {})
        status = resp_obj.get("status")
        data = resp_obj.get("data", {})
        result = data.get("result")

        # 极验 4 代校验通过标识: status == "success" 且 result == "success" (或兼容 "match")
        is_success = (status == "success" and result in ("success", "match"))

        if is_success:
            pass_token = data.get("pass_token", "--")
            lot_num = data.get("lot_number", "--")
            captcha_output = data.get("captcha_output", "--")
            msg = f"🎉 校验通过 (result: {result})！pass_token: {pass_token[:24]}... (已自动复制)"
            self.lbl_verify_res.config(text=msg, foreground="#16a34a")
            self.lbl_status.config(text="状态: ✅ 校验成功！凭据已自动存入剪贴板", foreground="#16a34a")
            
            # 尝试写入剪贴板
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(pass_token)
            except Exception:
                pass
        else:
            reason = data.get("reason", resp_obj.get("msg", "坐标或轨迹不匹配"))
            msg = f"❌ 校验未通过 (result: {result or status}) - 原因: {reason}"
            self.lbl_verify_res.config(text=msg, foreground="#dc2626")
            self.lbl_status.config(text=f"状态: ❌ 校验未通过 - {reason}", foreground="#dc2626")

    def _on_verify_error(self, err_msg: str):
        self.btn_verify.config(state="normal")
        self.lbl_status.config(text=f"状态: 校验请求出错 - {err_msg}", foreground="#dc2626")
        self.lbl_verify_res.config(text=f"❌ 请求失败: {err_msg}", foreground="#dc2626")

    def save_sample(self):
        """保存当前样本到本地 samples 文件夹"""
        if self.bg_orig_image is None:
            self.lbl_status.config(text="状态: 当前无有效验证码样本可保存", foreground="#ea580c")
            return

        save_dir = os.path.join(os.path.dirname(__file__), "samples")
        os.makedirs(save_dir, exist_ok=True)

        timestamp = int(time.time() * 1000)
        lot = self.current_data.get("lot_number", "sample")[:12]
        base_name = f"{timestamp}_{lot}"

        bg_path = os.path.join(save_dir, f"{base_name}_bg.jpg")
        self.bg_orig_image.convert("RGB").save(bg_path, "JPEG", quality=95)

        ques_files = []
        for idx, q_img in enumerate(self.ques_orig_images):
            q_path = os.path.join(save_dir, f"{base_name}_ques_{idx+1}.png")
            q_img.save(q_path, "PNG")
            ques_files.append(os.path.basename(q_path))

        userresponse = GeetestWordPayloadBuilder.format_userresponse(self.click_points)

        anno_data = {
            "timestamp": timestamp,
            "lot_number": self.current_data.get("lot_number"),
            "captcha_id": self.entry_id.get().strip(),
            "bg_image": os.path.basename(bg_path),
            "ques_images": ques_files,
            "click_points_raw": self.click_points,
            "userresponse": userresponse,
            "raw_data": self.current_data,
        }
        json_path = os.path.join(save_dir, f"{base_name}_annotation.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(anno_data, f, ensure_ascii=False, indent=2)

        self.lbl_status.config(
            text=f"状态: 样本已保存至 samples/ (lot: {lot[:8]}...)", 
            foreground="#16a34a"
        )
        print(f"[+] 样本与标注已静默保存: {json_path}")


def main():
    root = tk.Tk()
    app = GeetestWordClickGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
