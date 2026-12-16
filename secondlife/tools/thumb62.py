import sys, cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
src, out, FONT = sys.argv[1], sys.argv[2], sys.argv[3]
W, H = 1920, 1080
im = Image.open(src).convert("RGB")                      # 1920x1080 원본 프레임
im = im.crop((480, 170, 1920, 980)).resize((W, H), Image.LANCZOS)
bgr = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
for sig, amt in ((1.6, 0.5), (0.8, 0.35)):
    bl = cv2.GaussianBlur(bgr, (0, 0), sig); bgr = cv2.addWeighted(bgr, 1 + amt, bl, -amt, 0)
hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
hsv[..., 1] = np.clip(hsv[..., 1] * 1.25, 0, 255); hsv[..., 2] = np.clip(hsv[..., 2] * 1.04, 0, 255)
bgr = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
im = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
d = ImageDraw.Draw(im, "RGBA")
# 악보를 가리키는 빨간 원 + 화살표
cx, cy, rx, ry = 815, 340, 265, 235
for w, col in ((16, (0, 0, 0, 255)), (9, (255, 40, 40, 255))):
    d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=col, width=w)
def f(sz): return ImageFont.truetype(FONT, sz)
def stroke_text(img, xy, text, sz, fill, strokes):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    for wd, col in strokes:
        m = Image.new("L", img.size, 0); ImageDraw.Draw(m).text(xy, text, font=f(sz), fill=255, stroke_width=wd)
        layer.paste(Image.new("RGBA", img.size, col + (255,)), (0, 0), m)
    m = Image.new("L", img.size, 0); ImageDraw.Draw(m).text(xy, text, font=f(sz), fill=255)
    layer.paste(Image.new("RGBA", img.size, fill + (255,)), (0, 0), m)
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0)); 
    shm = layer.split()[3].filter(ImageFilter.GaussianBlur(8)); sh.paste(Image.new("RGBA", img.size, (0, 0, 0, 170)), (10, 12), shm)
    return Image.alpha_composite(Image.alpha_composite(img.convert("RGBA"), sh), layer)
BLACK = (10, 8, 8)
im = stroke_text(im, (60, 700), "도전 62일차", 175, (255, 221, 0), [(22, BLACK)])
im = stroke_text(im, (60, 880), "악보가 개미 크기", 150, (255, 255, 255), [(20, BLACK)])
# 개미 말풍선 느낌의 소품: 악보 옆 "이게 보여요?"
im = stroke_text(im, (600, 120), "이게 보여요?!", 120, (255, 255, 255), [(16, (200, 20, 20)), (8, BLACK)]) if False else im
im.convert("RGB").save(out, quality=93, subsampling=0, optimize=True)
print(im.size)
