# -*- coding: utf-8 -*-
"""把文字渲染成 128x64 单色点阵，供 OLED 显示（中文由电脑端处理）。"""

import base64
import io
import os

from PIL import Image, ImageDraw, ImageFont

W, H = 128, 64
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
]


def _font(size=12):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_lines(text, font):
    """按像素宽度逐字换行，返回行列表。"""
    img = Image.new("1", (W, 8), 0)
    d = ImageDraw.Draw(img)
    lines = []
    for raw in (text or "").splitlines() or [""]:
        cur = ""
        for ch in raw:
            if d.textlength(cur + ch, font=font) <= W - 2:
                cur += ch
            else:
                lines.append(cur)
                cur = ch
        lines.append(cur)
    return lines


def render_text(text, font_size=11, max_lines=5):
    """把文本画成 128x64 图像，返回 PIL Image（模式 1）。"""
    img = Image.new("1", (W, H), 0)
    d = ImageDraw.Draw(img)
    font = _font(font_size)

    lines = _wrap_lines(text, font)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and d.textlength(last + "...", font=font) > W - 2:
            last = last[:-1]
        lines[-1] = last + "..."

    y = 1
    for line in lines:
        d.text((1, y), line, font=font, fill=1)
        y += font_size + 1
    return img


def to_ssd1306_bytes(img):
    """转换为 SSD1306 页格式：8 页 x 128 列，每字节 8 个竖向像素（低位在上）。"""
    buf = bytearray(W * H // 8)
    px = img.load()
    for page in range(H // 8):
        base = page * W
        for x in range(W):
            b = 0
            for bit in range(8):
                y = page * 8 + bit
                if px[x, y]:
                    b |= (1 << bit)
            buf[base + x] = b
    return bytes(buf)


def render_message(text, font_size=11, max_lines=5):
    """返回 base64 后的点阵，可直接发给板子。"""
    img = render_text(text, font_size, max_lines)
    return base64.b64encode(to_ssd1306_bytes(img)).decode("ascii")


if __name__ == "__main__":
    print("base64 length =", len(render_message("测试")))


MAX_SCROLL_H = 1024


def _pack(img):
    """通用点阵打包：8 页 × W 列为一页，低位在上。"""
    w, h = img.size
    buf = bytearray(w * h // 8)
    px = img.load()
    for page in range(h // 8):
        base = page * w
        for x in range(w):
            b = 0
            for bit in range(8):
                if px[x, page * 8 + bit]:
                    b |= (1 << bit)
            buf[base + x] = b
    return bytes(buf)


def render_scroll(text, font_size=11, max_height=MAX_SCROLL_H):
    """把整段回复渲染成 128×N 的长图，供板子滚屏。

    返回 (base64, 高度像素)；如果短到一屏就能装下，返回 None。
    """
    font = _font(font_size)
    lines = _wrap_lines(text or "", font)
    h = (len(lines) * (font_size + 1) + 2 + 7) // 8 * 8
    if h <= H:
        return None
    if h > max_height:
        h = max_height
        lines = lines[: h // (font_size + 1)]
    img = Image.new("1", (W, h), 0)
    d = ImageDraw.Draw(img)
    y = 1
    for line in lines:
        if y + font_size > h:
            break
        d.text((1, y), line, font=font, fill=1)
        y += font_size + 1
    return base64.b64encode(_pack(img)).decode("ascii"), h
