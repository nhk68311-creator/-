# -*- coding: utf-8 -*-
"""
세컨드라이프 연습 영상 자동 편집기 v2

  [타이틀 3초 + 배경음악]
  → [연습 전 영상 + 나레이션 + 배경음악 + 자막 + 펀치라인 줌/효과음]
  ~~ 디졸브 ~~
  → [실제 연습 영상 + 하이라이트 줌/효과음]
  → [엔딩 3초 + 배경음악]
  + 썸네일 (가장 인상적인 장면을 얼굴 기준으로 클로즈업)

에피소드 폴더
  연습전.mp4 / 나레이션.mp3 / 연습.mp4   (필수)
  정보.txt / 대본.txt / 썸네일.jpg        (선택)
편집기 폴더
  효과음/   boing_*.mp3, zoom_*.mp3, scratch_*.mp3, laugh_*.mp3 (없으면 효과음 생략)
  배경음악/ *.mp3                                              (없으면 배경음악 생략)

사용: python make_video.py "C:\\세컨드라이프\\60일차"
필요: Python 3.9+, Pillow, ffmpeg/ffprobe, (선택) opencv-python-headless + numpy → 얼굴 인식
"""
import argparse
import json
import math
import random
import re
import shutil
import subprocess
import sys
from array import array
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

try:
    import cv2
    import numpy as np
except ImportError:  # 얼굴 인식 없이도 동작 (화면 가운데 기준)
    cv2 = None
    np = None

APP_DIR = Path(__file__).resolve().parent
SFX_DIR = APP_DIR / "효과음"
BGM_DIR = APP_DIR / "배경음악"
MEME_DIR = APP_DIR / "짤"
FONT_DIR = APP_DIR / "글꼴"
NAMED_FONTS = {"도현": "DoHyeon-Regular.ttf", "배민도현": "DoHyeon-Regular.ttf", "도현체": "DoHyeon-Regular.ttf"}
NAMED_COLORS = {"흰색": (255, 255, 255), "하양": (255, 255, 255), "white": (255, 255, 255),
                "노랑": (255, 221, 0), "노란색": (255, 221, 0), "yellow": (255, 221, 0)}

FPS = 30
FORMATS = {
    "youtube": {"size": (1920, 1080), "label": "유튜브"},
    "shorts": {"size": (1080, 1920), "label": "쇼츠"},
}
VIDEO_EXTS = [".mp4", ".mov", ".m4v", ".mkv", ".avi"]
AUDIO_EXTS = [".mp3", ".wav", ".m4a", ".aac", ".ogg"]

# 연출 설정
ZOOM_AMOUNT = 0.45      # 1.45배 확대
ZOOM_IN = 0.12          # 확대 들어가는 시간(초) - 짧을수록 '훅' 들어감
ZOOM_HOLD = 1.3         # 확대 유지 시간(초)
ZOOM_OUT = 0.35         # 원래대로 돌아오는 시간(초)
AMBIENT_AMOUNT = 0.10   # 평소 천천히 줌인/줌아웃 폭 (1.0배 ↔ 1.10배)
AMBIENT_PERIOD = 12.0   # 천천히 줌 한 바퀴(들어갔다 나오기) 시간(초)
SUPERSAMPLE = 2         # 느린 줌 떨림 방지용 내부 확대 배율 (1이면 빠르지만 살짝 떨릴 수 있음)
PRACTICE_CAP_DUR = 3.4  # 연습 영상 예능 자막 표시 시간(초)
CAP_FADE = 0.6          # 예능 자막 말풍선이 천천히 나타나고 사라지는 시간(초)
FACE_MAX_FRAC = 0.42    # 최대 확대 = 얼굴이 화면 높이의 42%가 될 때까지 (얼굴까지만)
UPPER_BODY_FRAC = 0.24  # 가장 넓을 때 = 얼굴이 화면 높이의 24% (상반신)
PERSON_PERIOD = 18.0    # 인물 중심 줌인↔줌아웃 한 바퀴(초)
FUN_BOX = (255, 64, 129)  # 연습 영상 예능 자막 박스 색 (핑크)
DISSOLVE = 1.0          # 연습전 → 연습 디졸브 길이(초)
INTRO_TAIL = 1.2        # 나레이션 끝난 뒤 여유(초)
BGM_TITLE_VOL = 0.5
BGM_UNDER_VOICE = 0.16
SFX_VOL = 0.8
SFX_PEAK_DB = -5.0      # 효과음은 파일마다 소리 크기가 달라서, 최대 소리를 이 값으로 맞춰 키운다 (너무 작아서 안 들리던 문제)
BGM_UNDER_PRACTICE = 0.14  # 연습 구간 배경음악 크기 (연습전 나레이션 구간과 같은 곡을 이어서)
PRACTICE_BGM = False    # 정보.txt 연습배경음악=켜기 일 때 True

# 예능 자막 스타일
YELLOW = (255, 221, 0)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)

FONT_CANDIDATES = [
    "C:/Windows/Fonts/malgunbd.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]

DEFAULT_INFO = {
    "채널": "세컨드라이프",
    "회차": "",
    "종목": "",
    "곡": "",
    "타이틀": "",
    "엔딩1": "오늘의 도전 끝!",
    "엔딩2": "구독 · 좋아요로 응원해 주세요",
    "연습라벨": "",         # 연습 영상 배지 둘째 줄 뒤에 붙일 말 (예: 실전 연습). 비우면 같은 배지
    "배지위": "",           # 좌상단 배지 윗줄 (비우면 채널 이름)
    "배지": "",             # 좌상단 배지 아랫줄 (비우면 타이틀, 예: 도전 61일차)
    "썸네일문구": "",
    "썸네일시간": "",       # 직접 고를 때: 연습 영상 기준 초 (예: 42.5)
    "줌": "",               # 직접 고를 때: 연습 영상 기준 시간들 (예: 0:12, 1:05)
    "줌개수": "",           # 자동 줌 개수 (비우면 영상 길이로 자동)
    "배경음악": "",         # 배경음악 폴더 안 파일 이름 (비우면 회차마다 돌아가며, 끄기 = 배경음악 없음)
    "타이틀카드": "",       # 끄기 → 맨 앞 타이틀 화면 없이 바로 시작
    "배지표시": "",         # 끄기 → 좌상단 배지 없음
    "나레이션화면": "",     # 연습 → 나레이션 화면을 연습 영상(처음 2초 + 하이라이트 디졸브)으로
    "나레이션중원본소리": "",  # 나레이션 중 원본 소리 크기 (0~1, 비우면 0.12)
    "자막글꼴": "",         # 나레이션 자막 글꼴: 도현 (배민 도현체) 또는 글꼴 파일 경로. 비우면 맑은 고딕
    "자막색": "",           # 나레이션 자막 색: 흰색 / 노랑 (비우면 노랑)
    "연습배경음악": "",     # 켜기 → 연습 영상 구간에도 배경음악을 작게 이어서 깔기
    "첫줄효과음": "",       # 켜기 → 첫 줄(도전 N일차) 확대 때 효과음. 기본은 효과음 없이 확대만
    "음질개선": "",         # 켜기 → 연습 영상 소리 울림 줄이기 + 목소리 또렷하게
    "얼굴보정": "",         # 켜기 → 피부 부드럽게, 밝고 따뜻한 색감
    "인물줌": "",           # 켜기 → 줌인/줌아웃을 인물 중심으로 (상반신 ↔ 얼굴)
    "연습펀치줌": "",       # 끄기 → 노래 구간에서 하이라이트 때 갑자기 확대하지 않음 (효과음·자막은 그대로)
    "자막스타일": "",       # 말풍선 → 연습 영상 예능 자막을 흰 말풍선 + 노란 글씨, 천천히 나타났다 사라짐
    "첫줄자막": "",         # 끄기 → 첫 줄(도전 N일차) 자막은 안 보이게 (소리·확대는 그대로)
    "쇼츠길이": "",         # 예: 60 → 쇼츠는 나레이션 + 노래 중 가장 신나는 부분만 60초 이내로
    "하이라이트쇼츠": "",   # 예: 2 → 노래 하이라이트만으로 된 쇼츠를 2개 더 (요약 쇼츠와 겹치지 않게)
    "하이라이트길이": "",   # 하이라이트 쇼츠 노래 길이(초). 비우면 55
    "효과음": "켜기",       # 끄기 로 쓰면 효과음 없음
    "첫마디속도": "",       # 예: 1.2 → 나레이션 첫 줄("도전 N일차.")만 1.2배 빠르게 (원본 파일은 그대로)
    "인물위치": "",         # 예: 0.78,0.52,0.2 → 얼굴 인식이 안 되는 영상(옆모습·화면 끝)에서 인물 중심 위치를 직접 지정 (x,y,얼굴높이 비율 0~1)
}


# ================================================================ 기본 유틸
def die(msg):
    print(f"\n[오류] {msg}")
    sys.exit(1)


def run(cmd, cwd=None):
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        print(proc.stderr[-3000:])
        die("ffmpeg 실행 중 문제가 생겼어요. 위 메시지를 확인해 주세요.")
    return proc.stdout


def run_bytes(cmd):
    proc = subprocess.run(cmd, capture_output=True)
    return proc.stdout if proc.returncode == 0 else b""


def check_tools():
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            die(f"{tool} 를 찾을 수 없어요. 사용법.md의 '설치' 단계를 먼저 해주세요.")


def probe(path):
    out = run(["ffprobe", "-v", "error", "-show_entries",
               "format=duration:stream=codec_type", "-of", "json", str(path)])
    data = json.loads(out)
    dur = float(data["format"]["duration"])
    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    return dur, has_audio


def find_file(folder, stem, exts, required=True):
    for ext in exts:
        for p in folder.iterdir():
            if p.is_file() and p.stem == stem and p.suffix.lower() == ext:
                return p
    if required:
        die(f"'{folder}' 폴더에 '{stem}' 파일({', '.join(exts)})이 없어요.")
    return None


def read_text(path):
    for enc in ("utf-8-sig", "cp949"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def parse_time(s):
    s = s.strip()
    if not s:
        return None
    try:
        if ":" in s:
            m, sec = s.split(":", 1)
            return int(m) * 60 + float(sec)
        return float(s)
    except ValueError:
        return None


def read_info(folder):
    info = dict(DEFAULT_INFO)
    p = folder / "정보.txt"
    if p.exists():
        for line in read_text(p).splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                info[k.strip()] = v.strip()
    if not info["회차"]:
        m = re.search(r"(\d+)", folder.name)
        info["회차"] = m.group(1) if m else ""
    if not info["타이틀"]:
        info["타이틀"] = f"도전 {info['회차']}일차" if info["회차"] else "오늘의 도전"
    return info


def read_script(folder):
    """대본.txt → [(자막문장, 줌여부)]. ★ 또는 [줌] 이 붙은 줄은 펀치라인으로 줌."""
    p = folder / "대본.txt"
    if not p.exists():
        return []
    out = []
    for raw in read_text(p).splitlines():
        mark = ("★" in raw) or ("[줌]" in raw)
        line = re.sub(r"\{[^}]*\}", "", raw)
        line = re.sub(r"\[[^\]]*\]", "", line).replace("★", "")
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            out.append((line, mark))
    if out and not any(m for _, m in out):
        # 표시가 없으면 자동: 마지막 줄(말장난) + 반전 느낌의 줄 1개
        idx = {len(out) - 1}
        for i, (t, _) in enumerate(out[:-1]):
            if t.endswith("?") or t.endswith("!") or "근데" in t or "잠깐" in t:
                idx.add(i)
                break
        out = [(t, i in idx) for i, (t, _) in enumerate(out)]
    return out


def read_meme_marks(folder):
    """대본.txt 줄 끝의 {짤:이름} → {대본 줄 번호: 이름}. 그 줄이 끝나면 나레이션을 멈추고 짤을 소리째 보여줌"""
    p = folder / "대본.txt"
    if not p.exists():
        return {}
    marks, idx = {}, 0
    for raw in read_text(p).splitlines():
        clean = re.sub(r"\{[^}]*\}", "", raw)
        clean = re.sub(r"\[[^\]]*\]", "", clean).replace("★", "").strip()
        if not clean:
            continue
        m = re.search(r"\{짤\s*:\s*([^}]+)\}", raw)
        if m:
            marks[idx] = m.group(1).strip()
        idx += 1
    return marks


MEME_MAX = 5.0   # 짤 최대 길이(초)


MEME_PRE_PAD = 0.12    # 나레이션이 끝난 뒤 짤이 나오기 전 여유(초)
MEME_POST_PAD = 0.18   # 짤이 끝난 뒤 나레이션이 다시 시작하기 전 여유(초)
MEME_FADE = 0.035      # 자르는 지점 앞뒤 페이드(초) - 딱 끊기는 소리 방지


def quiet_cut(narration, words, line_end):
    """줄 끝(line_end) 뒤, 다음 단어가 시작하기 전 틈 중에서 소리가 가장 작은 시각 → 말이 잘리지 않는 자르는 지점.
    단어 시간은 실제 소리와 조금 어긋나므로, 단어 끝 시각이 아니라 실제 소리 크기를 보고 고른다."""
    nxt = [w["start"] for w in words if w["start"] >= line_end - 0.005]
    dur = probe(narration)[0]
    next_start = min(nxt) if nxt else dur
    lo = line_end - 0.06
    hi = min(next_start - 0.03, line_end + (0.45 if not nxt else 0.40))
    if hi <= lo + 0.02:       # 틈이 아주 좁으면 가운데
        return max(0.0, (line_end + next_start) / 2 if nxt else line_end + 0.1)
    if np is None:
        return (lo + hi) / 2
    rate = 16000
    raw = run_bytes(["ffmpeg", "-v", "error", "-i", str(narration), "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"])
    a = np.frombuffer(raw[: len(raw) // 2 * 2], dtype=np.int16).astype(np.float32)
    fr = int(rate * 0.01)
    i0, i1 = int(lo * rate), min(int(hi * rate), len(a))
    best, best_t = None, (lo + hi) / 2
    for i in range(i0, max(i0 + 1, i1 - fr), fr // 2):
        e = float(np.sqrt((a[i:i + fr] ** 2).mean() + 1e-9))
        mid_bias = abs((i / rate) - (lo + hi) / 2) * 0.02     # 같은 크기면 가운데 쪽
        if best is None or e + mid_bias < best:
            best, best_t = e + mid_bias, i / rate + 0.005
    return best_t


def insert_meme_pauses(narration, words, inserts, out_dir):
    """inserts: [(나레이션 시각 T, 짤 경로, 길이 d, 짤소리 여부)] → T에서 나레이션을 멈추고 짤을 끼움.
    자르는 앞뒤에 짧은 페이드 + 짤 앞뒤 여유(무음)를 둬서 말이 뚝 끊기지 않음.
    반환: (새 나레이션, 시간 옮긴 단어들, [(짤, 화면 시작, 길이, 소리여부)])"""
    inserts = sorted(inserts, key=lambda x: x[0])
    fc, labels, prev = [], [], 0.0
    fmt = "aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=mono"
    for k, (t, _, d, _) in enumerate(inserts):
        fin = f"afade=t=in:st=0:d={MEME_FADE}," if k > 0 else ""
        seg = max(t - prev, 0.0)
        fout = f"afade=t=out:st={max(seg - MEME_FADE, 0):.3f}:d={MEME_FADE}"
        fc.append(f"[0:a]atrim={prev:.3f}:{t:.3f},asetpts=PTS-STARTPTS,{fmt},{fin}{fout}[s{k}]")
        fc.append(f"anullsrc=r=44100:cl=mono,atrim=0:{MEME_PRE_PAD + d + MEME_POST_PAD:.3f},{fmt}[z{k}]")
        labels += [f"[s{k}]", f"[z{k}]"]
        prev = t
    fc.append(f"[0:a]atrim=start={prev:.3f},asetpts=PTS-STARTPTS,{fmt},afade=t=in:st=0:d={MEME_FADE}[s_end]")
    labels.append("[s_end]")
    fc.append(f"{''.join(labels)}concat=n={len(labels)}:v=0:a=1[o]")
    out_dir.mkdir(exist_ok=True)
    out = out_dir / "_나레이션_짤.wav"
    run(["ffmpeg", "-y", "-i", str(narration), "-filter_complex", ";".join(fc), "-map", "[o]", str(out)])
    new_words = []
    for w in words:
        sh = sum(MEME_PRE_PAD + d + MEME_POST_PAD for t, _, d, _ in inserts if w["start"] >= t - 1e-6)
        new_words.append({**w, "start": w["start"] + sh, "end": w["end"] + sh})
    plan, acc = [], 0.0
    for t, m, d, a in inserts:
        plan.append((m, t + acc + MEME_PRE_PAD, d, a))
        acc += MEME_PRE_PAD + d + MEME_POST_PAD
    return out, new_words, plan


def find_meme(name, folder):
    for d in (folder / "짤", MEME_DIR):
        if d.is_dir():
            for p in sorted(d.iterdir()):
                if p.suffix.lower() in VIDEO_EXTS and name.replace(" ", "") in p.stem.replace(" ", ""):
                    return p
    return None


# ================================================================ 그래픽
_font_path = None


def font(size):
    global _font_path
    if _font_path is None:
        _font_path = next((f for f in FONT_CANDIDATES if Path(f).exists()), "")
        if not _font_path:
            die("한글 폰트를 찾지 못했어요. (맑은 고딕이 있어야 해요)")
    return ImageFont.truetype(_font_path, size)


def text_size(draw, text, fnt, stroke=0):
    l, t, r, b = draw.textbbox((0, 0), text, font=fnt, stroke_width=stroke)
    return r - l, b - t


def wrap(draw, text, fnt, max_w):
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if text_size(draw, trial, fnt)[0] <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    out = []
    for ln in lines:
        while text_size(draw, ln, fnt)[0] > max_w and len(ln) > 1:
            cut = len(ln)
            while cut > 1 and text_size(draw, ln[:cut], fnt)[0] > max_w:
                cut -= 1
            out.append(ln[:cut])
            ln = ln[cut:]
        out.append(ln)
    return out


def draw_center_lines(draw, items, W, center_y, gap):
    sizes = [text_size(draw, t, f, s) for t, f, _, s in items]
    total = sum(h for _, h in sizes) + gap * (len(items) - 1)
    y = center_y - total / 2
    for (t, f, fill, s), (w, h) in zip(items, sizes):
        draw.text(((W - w) / 2, y), t, font=f, fill=fill,
                  stroke_width=s, stroke_fill=BLACK, anchor="la")
        y += h + gap


def gradient_bg(W, H):
    col = Image.new("RGB", (1, H))
    top, bottom = (28, 24, 48), (8, 8, 14)
    px = col.load()
    for y in range(H):
        k = y / (H - 1)
        px[0, y] = tuple(int(top[i] * (1 - k) + bottom[i] * k) for i in range(3))
    return col.resize((W, H))


def make_card(path, W, H, lines):
    img = gradient_bg(W, H)
    d = ImageDraw.Draw(img)
    base = min(W, H)
    items = []
    for text, scale, color in lines:
        if not text:
            continue
        f = font(int(base * scale))
        for ln in wrap(d, text, f, W * 0.88):
            items.append((ln, f, color, max(2, int(base * scale * 0.08))))
    draw_center_lines(d, items, W, H / 2, int(base * 0.03))
    img.save(path)


CAPTION_STYLE = {"font": None, "color": YELLOW}


def caption_font(size, text):
    """나레이션 자막 글꼴. 지정 글꼴에 없는 글자(드문 한글 등)가 있으면 기본 글꼴로"""
    fp = CAPTION_STYLE["font"]
    if fp:
        try:
            text.encode("euc-kr")   # 도현체는 KS X 1001 글자(한글 2,350자 등)만 있음
            return ImageFont.truetype(str(fp), size)
        except UnicodeEncodeError:
            pass
    return font(size)


def make_caption(path, text, W, H):
    if CAPTION_STYLE["font"]:
        text = text.replace("…", "...").replace("·", ".")
    size = int(min(W, H) * (0.062 if W > H else 0.066))
    f = caption_font(size, text)
    stroke = max(3, size // 9)
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines = wrap(tmp, text, f, W * 0.86)
    gap = size // 5
    sizes = [text_size(tmp, ln, f, stroke) for ln in lines]
    w = max(s[0] for s in sizes) + stroke * 2
    h = sum(s[1] for s in sizes) + gap * (len(lines) - 1) + stroke * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = stroke
    for ln, (lw, lh) in zip(lines, sizes):
        d.text(((w - lw) / 2 + stroke, y), ln, font=f, fill=CAPTION_STYLE["color"],
               stroke_width=stroke, stroke_fill=BLACK, anchor="la")
        y += lh + gap
    img.save(path)
    return w, h


def make_series_badge(path, top, main, W, H):
    """좌상단 시리즈 배지: 작은 흰 글씨(채널) + 큰 노란 글씨(도전 N일차), 반투명 어두운 박스"""
    base = min(W, H)
    s_top, s_main = int(base * 0.026), int(base * 0.046)
    f_top, f_main = font(s_top), font(s_main)
    stroke = max(2, s_main // 12)
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    tw, th = text_size(tmp, top, f_top) if top else (0, 0)
    mw, mh = text_size(tmp, main, f_main, stroke)
    pad_x, pad_y, gap = s_main // 2, s_main // 3, s_top // 3 if top else 0
    w = max(tw, mw) + pad_x * 2
    h = th + gap + mh + pad_y * 2 + s_main // 8
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=s_main // 2, fill=(0, 0, 0, 150))
    d.rectangle([0, s_main // 3, max(3, s_main // 10), h - 1 - s_main // 3], fill=YELLOW + (255,))
    y = pad_y
    if top:
        d.text((pad_x, y), top, font=f_top, fill=WHITE, anchor="la")
        y += th + gap
    d.text((pad_x, y), main, font=f_main, fill=YELLOW, stroke_width=stroke,
           stroke_fill=BLACK, anchor="la")
    img.save(path)


def make_badge(path, text, W, H):
    size = int(min(W, H) * 0.036)
    f = font(size)
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    tw, th = text_size(tmp, text, f)
    pad_x, pad_y = size // 2, size // 3
    img = Image.new("RGBA", (tw + pad_x * 2, th + pad_y * 2 + size // 6), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, img.width - 1, img.height - 1],
                        radius=size // 2, fill=(255, 221, 0, 235))
    d.text((pad_x, pad_y), text, font=f, fill=BLACK, anchor="la")
    img.save(path)


# ================================================================ 분석 (소리 / 얼굴)
def audio_envelope(path, win=0.25):
    """0.25초 단위 소리 크기(RMS) 목록"""
    rate = 8000
    raw = run_bytes(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1",
                     "-ar", str(rate), "-f", "s16le", "-"])
    if not raw:
        return []
    n = int(rate * win)
    if np is not None:
        a = np.frombuffer(raw[: len(raw) // 2 * 2], dtype=np.int16).astype(np.float32)
        k = len(a) // n
        if k == 0:
            return []
        return list(np.sqrt((a[: k * n].reshape(k, n) ** 2).mean(axis=1)))
    a = array("h")
    a.frombytes(raw[: len(raw) // 2 * 2])
    return [math.sqrt(sum(x * x for x in a[i:i + n]) / n) for i in range(0, len(a) - n + 1, n)]


def loud_moments(path, dur, count, min_gap=8.0, edge=2.0, win=0.25):
    """소리가 확 커지는 순간 = 하이라이트 후보 (시간 목록, 큰 순)"""
    env = audio_envelope(path, win)
    if not env:
        return []
    med = sorted(env)[len(env) // 2] or 1.0
    # 2초 이동평균 대비 튀는 정도 + 절대 크기
    k = int(2 / win)
    scores = []
    for i, v in enumerate(env):
        lo, hi = max(0, i - k), min(len(env), i + k + 1)
        local = sum(env[lo:hi]) / (hi - lo)
        scores.append((v / med) + 0.5 * (v / (local or 1.0)))
    order = sorted(range(len(env)), key=lambda i: scores[i], reverse=True)
    picked = []
    for i in order:
        j = i  # 소리가 커지기 시작한 순간으로 당기기
        while j > 0 and env[j - 1] > 0.6 * env[i] and i - j < int(2 / win):
            j -= 1
        t = max(0.0, j * win - 0.1)
        if t < edge or t > dur - edge - ZOOM_HOLD:
            continue
        if all(abs(t - p) >= min_gap for p in picked):
            picked.append(t)
        if len(picked) >= count:
            break
    return picked


def grab_frame(path, t, max_w=None):
    """영상의 t초 장면을 PIL 이미지로 (회전 자동 반영)"""
    vf = ["-vf", f"scale='min({max_w},iw)':-2"] if max_w else []
    data = run_bytes(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.2f}", "-i", str(path),
                      "-frames:v", "1", *vf, "-f", "image2pipe", "-vcodec", "png", "-"])
    if not data:
        return None
    import io
    return Image.open(io.BytesIO(data)).convert("RGB")


_cascades = None


def _load_cascade(name):
    xml = Path(cv2.data.haarcascades) / name
    cc = cv2.CascadeClassifier()
    try:
        fs = cv2.FileStorage(xml.read_text(encoding="utf-8"), cv2.FILE_STORAGE_READ | cv2.FILE_STORAGE_MEMORY)
        ok = cc.read(fs.getFirstTopLevelNode())   # 한글 경로에서도 되도록 메모리로 읽음
    except Exception:
        ok = cc.load(str(xml))
    return cc if ok and not cc.empty() else None


def face_detector():
    """OpenCV 얼굴 인식기 목록 (정면, 정면2, 옆얼굴)"""
    global _cascades
    if cv2 is None or not hasattr(cv2, "CascadeClassifier"):  # opencv 5는 미지원 → <5 설치
        return None
    if _cascades is None:
        _cascades = [c for c in (_load_cascade(n) for n in (
            "haarcascade_frontalface_default.xml", "haarcascade_frontalface_alt2.xml",
            "haarcascade_profileface.xml")) if c is not None]
    return _cascades or None


def find_faces(img):
    """모든 얼굴 후보 → [(cx, cy, h)] (정면 2종 + 옆얼굴 좌우)"""
    dets = face_detector()
    if not dets or img is None:
        return []
    small = img.copy()
    small.thumbnail((960, 960))
    W, H = small.size
    gray = cv2.equalizeHist(cv2.cvtColor(np.array(small), cv2.COLOR_RGB2GRAY))
    mn = max(24, int(min(W, H) * 0.06))
    out = []
    for i, det in enumerate(dets):
        for flip in ((False, True) if i == len(dets) - 1 else (False,)):
            g = cv2.flip(gray, 1) if flip else gray
            for x, y, w, h in det.detectMultiScale(g, scaleFactor=1.1, minNeighbors=5, minSize=(mn, mn)):
                if flip:
                    x = W - x - w
                out.append(((x + w / 2) / W, (y + h / 2) / H, h / H))
    return out


def near_person(cands, ref, dx=0.15, dy=0.15):
    """고정 카메라: 평소 위치(ref) 근처, 비슷한 크기의 후보만 → 가장 가까운 것"""
    ok = [c for c in cands if abs(c[0] - ref[0]) < dx and abs(c[1] - ref[1]) < dy and 0.6 < c[2] / ref[2] < 1.7]
    return min(ok, key=lambda c: abs(c[0] - ref[0]) + abs(c[1] - ref[1])) if ok else None


def find_face(img):
    """가장 큰 얼굴 → (cx, cy, h) 0~1 비율. 정면이 안 잡히면 옆얼굴(좌우)까지. 없으면 None"""
    dets = face_detector()
    if not dets or img is None:
        return None
    small = img.copy()
    small.thumbnail((960, 960))
    W, H = small.size
    gray = cv2.equalizeHist(cv2.cvtColor(np.array(small), cv2.COLOR_RGB2GRAY))
    mn = max(24, int(min(W, H) * 0.06))
    for i, det in enumerate(dets):
        for flip in ((False, True) if i == len(dets) - 1 else (False,)):
            g = cv2.flip(gray, 1) if flip else gray
            faces = det.detectMultiScale(g, scaleFactor=1.1, minNeighbors=5, minSize=(mn, mn))
            if len(faces):
                x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
                if flip:
                    x = W - x - w
                return ((x + w / 2) / W, (y + h / 2) / H, h / H)
    return None


_tracks = {}
FORCED_PERSON = None   # 정보.txt 인물위치 → (x, y, 얼굴높이)


def person_track(path, dur, step=3.0):
    """영상 전체에서 step초마다 얼굴 위치 → [(t, fx, fy, fh)] (고정 카메라에서 인물 따라가기용)"""
    key = (str(path), dur)
    if key not in _tracks:
        out = []
        t = min(1.0, dur / 2)
        while t < dur:
            f = find_face(grab_frame(path, t, 960))
            if f:
                out.append((t, *f))
            t += step
        if out and np is not None:   # 벽 무늬 같은 엉뚱한 검출 걸러내기
            ref = tuple(np.median(np.array([o[1:] for o in out]), axis=0))
            out = [o for o in out if near_person([o[1:]], ref, 0.2, 0.2)]
        _tracks[key] = out
    return _tracks[key]


def person_at(track, t=None, win=10.0):
    """t 근처(±win초) 얼굴 위치의 중앙값. 엉뚱한 검출은 버림. t=None이면 전체"""
    if not track:
        return None
    near = [x for x in track if t is None or abs(x[0] - t) <= win] or track
    a = np.array([x[1:] for x in near]) if np is not None else None
    if a is None:
        return near[len(near) // 2][1:]
    med = np.median(a, axis=0)
    good = a[np.abs(a[:, 0] - med[0]) < 0.12]
    return tuple(np.median(good if len(good) else a, axis=0))


def sharpness(img):
    if cv2 is None or img is None:
        return 1.0
    small = img.copy()
    small.thumbnail((640, 640))
    return float(cv2.Laplacian(cv2.cvtColor(np.array(small), cv2.COLOR_RGB2GRAY), cv2.CV_64F).var())


def focus_point(path, t):
    """줌할 위치: 얼굴 중심, 없으면 화면 가운데 약간 위"""
    img = grab_frame(path, t, 960)
    face = find_face(img)
    size = img.size if img else (16, 9)
    if face:
        return face[0], face[1], size
    return 0.5, 0.42, size


# ================================================================ 줌 / 효과음 준비
def sfx_library():
    if not SFX_DIR.exists():
        return {}
    lib = {}
    for p in sorted(SFX_DIR.iterdir()):
        if p.suffix.lower() in AUDIO_EXTS:
            kind = p.stem.split("_")[0].lower()
            lib.setdefault(kind, []).append(p)
    return lib


_SFX_GAIN = {}


def sfx_gain_db(path):
    """효과음 파일의 최대 소리를 SFX_PEAK_DB로 맞추기 위한 증폭량(dB). 최대 +24dB"""
    key = str(path)
    if key not in _SFX_GAIN:
        log = subprocess.run(["ffmpeg", "-v", "info", "-i", key, "-af", "volumedetect", "-f", "null", "-"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
        m = re.search(r"max_volume: ([-0-9.]+) dB", log)
        _SFX_GAIN[key] = max(0.0, min(24.0, SFX_PEAK_DB - float(m.group(1)))) if m else 0.0
    return _SFX_GAIN[key]


def pick_sfx(lib, prefer, rng):
    for kind in prefer:
        if lib.get(kind):
            return rng.choice(lib[kind])
    allf = [p for v in lib.values() for p in v]
    return rng.choice(allf) if allf else None


def to_base_px(fx, fy, src_size, W, H):
    """원본 영상 비율 좌표 → 흐린배경 맞춤 후 화면 픽셀 좌표"""
    sw, sh = src_size
    s = min(W / sw, H / sh)
    ox, oy = (W - sw * s) / 2, (H - sh * s) / 2
    return ox + fx * sw * s, oy + fy * sh * s


def zoom_filter(events, W, H, home, person=None):
    """home=(x, y) 기본 중심(픽셀).
    person=(zmin, zmax, dy) 이면 인물 중심 줌: 상반신(zmin) ↔ 얼굴(zmax) 사이를 천천히 오가고,
      넓을수록 중심을 dy픽셀 아래(가슴 쪽)로. person 없으면 기존처럼 1.0~1.1 천천히.
    events: [{'t','px','py', 'amt'(선택)}] 순간에 그 위치로 '훅' 확대(펀치 줌)"""
    ss = SUPERSAMPLE
    bumps, xs, ys = [], f"{home[0]:.1f}", f"{home[1]:.1f}"
    for e in sorted(events, key=lambda e: e["t"], reverse=True):
        st = e["t"]
        end = st + ZOOM_IN + ZOOM_HOLD + ZOOM_OUT
        amt = e.get("amt", ZOOM_AMOUNT)
        bumps.append(f"{amt:.3f}*min(clip((it-{st:.2f})/{ZOOM_IN},0,1),clip(({end:.2f}-it)/{ZOOM_OUT},0,1))")
        xs = f"if(between(it,{st:.2f},{end:.2f}),{e['px']:.1f},{xs})"
        ys = f"if(between(it,{st:.2f},{end:.2f}),{e['py']:.1f},{ys})"
    if person:
        zmin, zmax, dy = person
        z = f"{zmin:.3f}+{zmax - zmin:.3f}*(0.5-0.5*cos(2*PI*it/{PERSON_PERIOD}))"
        yexpr = f"({ys})+({zmax:.3f}-zoom)/{max(zmax - zmin, 0.01):.3f}*{dy:.1f}"
    else:
        z = f"1+{AMBIENT_AMOUNT}*(0.5-0.5*cos(2*PI*it/{AMBIENT_PERIOD}))"
        yexpr = ys
    if bumps:
        z += "+" + "+".join(bumps)
    pre = f"scale={W * ss}:{H * ss}:flags=bicubic," if ss > 1 else ""
    return (f"{pre}zoompan=z='{z}':x='clip(({xs})*{ss}-iw/zoom/2,0,iw-iw/zoom)':"
            f"y='clip(({yexpr})*{ss}-ih/zoom/2,0,ih-ih/zoom)':d=1:s={W}x{H}:fps={FPS},")


def person_zoom_range(fh_frac):
    """얼굴 높이 비율 → (상반신 배율, 얼굴 배율)"""
    zmax = min(2.6, max(1.0, FACE_MAX_FRAC / max(fh_frac, 0.01)))
    zmin = min(zmax * 0.8, max(1.0, UPPER_BODY_FRAC / max(fh_frac, 0.01)))
    return zmin, zmax


def make_bubble_caption(path, text, W, H):
    """연습 영상 예능 자막: 흰 말풍선 + 노란 글씨(진한 테두리). 꼬리는 오른쪽 아래(인물 쪽)"""
    size = int(min(W, H) * (0.056 if W > H else 0.06))
    f = font(size)
    stroke = max(3, size // 9)
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines = wrap(tmp, text, f, W * 0.5)
    gap = size // 5
    sizes = [text_size(tmp, ln, f, stroke) for ln in lines]
    pad_x, pad_y = int(size * 0.8), int(size * 0.55)
    bw = max(x[0] for x in sizes) + pad_x * 2
    bh = sum(x[1] for x in sizes) + gap * (len(lines) - 1) + pad_y * 2
    tail = int(size * 0.9)
    sh = max(4, size // 10)   # 그림자
    img = Image.new("RGBA", (bw + sh, bh + tail + sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for off, col in ((sh, (0, 0, 0, 90)), (0, (255, 255, 255, 250))):
        d.rounded_rectangle([off, off, bw - 1 + off, bh - 1 + off], radius=int(bh * 0.45), fill=col,
                            outline=(40, 40, 40, 255) if off == 0 else None, width=max(2, size // 18))
        tx = int(bw * 0.72) + off
        d.polygon([(tx, bh - 3 + off), (tx + tail, bh - 3 + off), (tx + int(tail * 1.3), bh + tail + off)], fill=col)
    tx = int(bw * 0.72)
    d.line([(tx, bh - 1), (tx + int(tail * 1.3), bh + tail), (tx + tail, bh - 1)], fill=(40, 40, 40, 255),
           width=max(2, size // 18))
    y = pad_y
    for ln, (lw, lh) in zip(lines, sizes):
        d.text(((bw - lw) / 2, y), ln, font=f, fill=YELLOW, stroke_width=stroke,
               stroke_fill=(70, 45, 0), anchor="la")
        y += lh + gap
    img.save(path)


def make_fun_caption(path, text, W, H):
    """연습 영상용 예능 자막: 핑크 박스 + 흰 글씨 + 검정 테두리"""
    size = int(min(W, H) * (0.058 if W > H else 0.062))
    f = font(size)
    stroke = max(3, size // 10)
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines = wrap(tmp, text, f, W * 0.8)
    gap = size // 5
    sizes = [text_size(tmp, ln, f, stroke) for ln in lines]
    pad_x, pad_y = size // 2, size // 3
    w = max(s[0] for s in sizes) + pad_x * 2
    h = sum(s[1] for s in sizes) + gap * (len(lines) - 1) + pad_y * 2 + size // 6
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=size // 2,
                        fill=FUN_BOX + (235,), outline=BLACK, width=max(3, size // 14))
    y = pad_y
    for ln, (lw, lh) in zip(lines, sizes):
        d.text(((w - lw) / 2, y), ln, font=f, fill=WHITE,
               stroke_width=stroke, stroke_fill=BLACK, anchor="la")
        y += lh + gap
    img.save(path)


def read_practice_captions(folder):
    """연습자막.txt → [(시간 or None, 문장)]. 줄 앞에 '0:42 ' 처럼 시간을 쓰면 그 시간에 표시"""
    p = folder / "연습자막.txt"
    if not p.exists():
        return []
    out = []
    for raw in read_text(p).splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(\d+:\d{1,2}(?:\.\d+)?|\d+(?:\.\d+)?)\s+(.+)$", line)
        if m and parse_time(m.group(1)) is not None:
            out.append((parse_time(m.group(1)), m.group(2).strip()))
        else:
            out.append((None, line))
    return out


def read_score_panels(folder):
    """연습악보.txt → [(시작, 끝, 이미지경로)]. 줄: '0:09-0:18 악보패널/패널_02.png' (연습 영상 기준 시간)"""
    p = folder / "연습악보.txt"
    if not p.exists():
        return []
    out = []
    for raw in read_text(p).splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(\S+)\s*[-~]\s*(\S+)\s+(.+)$", line)
        if not m:
            continue
        a, b = parse_time(m.group(1)), parse_time(m.group(2))
        img = folder / m.group(3).strip()
        if a is not None and b is not None and b > a and img.exists():
            out.append((a, b, img))
    return out


def make_panel(src, dst, W, H):
    """악보 패널 이미지를 화면 폭에 맞춰 줄여서 저장"""
    im = Image.open(src).convert("RGBA")
    w = int(W * (0.90 if W > H else 0.95))
    im = im.resize((w, int(im.height * w / im.width)), Image.LANCZOS)
    im.save(dst)


def schedule_practice_captions(caps, highlights, p_dur):
    """시간 없는 자막은 하이라이트 순서대로, 남으면 빈 구간에 고르게 배치"""
    placed = [(t, s) for t, s in caps if t is not None and t < p_dur - 1]
    free = [s for t, s in caps if t is None]
    for t in highlights:
        if not free:
            break
        if all(abs(t - pt) > PRACTICE_CAP_DUR for pt, _ in placed):
            placed.append((t + 0.1, free.pop(0)))
    # 남은 자막: 영상을 고르게 나눈 지점 중 다른 자막과 겹치지 않는 곳에 순서대로
    grid = [p_dur * (k + 1) / (len(free) * 2 + 1) for k in range(len(free) * 2)]
    for s in free:
        cands = [x for x in grid if 2 < x < p_dur - PRACTICE_CAP_DUR
                 and all(abs(x - pt) > PRACTICE_CAP_DUR + 0.5 for pt, _ in placed)]
        if cands:
            placed.append((cands[0], s))
    placed.sort()
    out = []
    for i, (t, s) in enumerate(placed):
        end = min(t + PRACTICE_CAP_DUR, placed[i + 1][0] - 0.1 if i + 1 < len(placed) else p_dur)
        out.append((t, end, s))
    return out


# ================================================================ 썸네일
THUMBS = {"유튜브": (1280, 720), "쇼츠": (1080, 1920)}


def crop_focus(img, aspect, fx, fy, face_h=None, face_frac=0.38):
    """(fx,fy) 중심으로 aspect 비율 크롭. 얼굴 크기를 알면 얼굴이 화면의 face_frac 높이가 되게 클로즈업"""
    Wi, Hi = img.size
    ch = Hi if not face_h else min(Hi, max(face_h * Hi / face_frac, Hi * 0.35))
    cw = ch * aspect
    if cw > Wi:
        cw, ch = Wi, Wi / aspect
    cx = min(max(fx * Wi, cw / 2), Wi - cw / 2)
    cy = min(max(fy * Hi + ch * 0.08, ch / 2), Hi - ch / 2)  # 얼굴을 살짝 위쪽에
    return img.crop((int(cx - cw / 2), int(cy - ch / 2), int(cx + cw / 2), int(cy + ch / 2)))


def best_scene(folder, info, files, highlights):
    """썸네일 장면 고르기 → (원본 이미지, 얼굴정보 or None, 설명)"""
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        p = folder / f"썸네일{ext}"
        if p.exists():
            img = Image.open(p).convert("RGB")
            return img, find_face(img), f"'{p.name}' 사진"
    t_manual = parse_time(info["썸네일시간"])
    if t_manual is not None:
        img = grab_frame(files["practice"], t_manual)
        return img, find_face(img), f"연습 영상 {t_manual:.1f}초 (직접 지정)"

    cands = [(files["practice"], t, 1.3, "연습") for t in highlights]
    pd, idur = files["p_dur"], files["i_dur"]
    cands += [(files["practice"], pd * k / 6, 1.0, "연습") for k in range(1, 6)]
    cands += [(files["intro"], idur * k / 4, 1.0, "연습전") for k in range(1, 4)]
    best = None
    for path, t, bonus, label in cands:
        img = grab_frame(path, t, 1280)
        if img is None:
            continue
        face = FORCED_PERSON or (near_person(find_faces(img), person_at(files["track"])) if files.get("track") else find_face(img))
        score = math.log1p(sharpness(img)) * bonus * (1 + 6 * face[2] if face else 0.3)
        if best is None or score > best[0]:
            best = (score, path, t, face is not None, label)
    if best is None:
        die("썸네일 장면을 뽑지 못했어요.")
    _, path, t, _, label = best
    img = grab_frame(path, t)
    face = FORCED_PERSON or (near_person(find_faces(img), person_at(files["track"])) if files.get("track") else find_face(img))
    return img, face, f"{label} 영상 {t:.1f}초 장면 (자동 선택)"


def make_thumbnails(folder, info, files, highlights):
    out_dir = folder / "완성"
    out_dir.mkdir(exist_ok=True)
    src, face, where = best_scene(folder, info, files, highlights)
    print(f"\n▶ 썸네일 만드는 중... ({where}, 얼굴 {'찾음' if face else '못 찾음 → 가운데 기준'})")
    fx, fy, fh = face if face else (0.5, 0.42, None)
    name = f"{info['회차']}일차" if info["회차"] else folder.name

    scene = crop_focus(src, 16 / 9, fx, fy, fh, 0.45).resize((1280, 720), Image.LANCZOS)   # 인물 위주 클로즈업
    scene_path = out_dir / f"{name}_썸네일장면.jpg"
    scene.save(scene_path, quality=92)
    print(f"  ✔ {scene_path}  (클로즈업 장면만)")

    sub = " · ".join(x for x in (info["종목"], info["곡"]) if x)
    results = [scene_path]
    for label, (W, H) in THUMBS.items():
        img = crop_focus(src, W / H, fx, fy, fh, 0.40 if W > H else 0.30).resize((W, H), Image.LANCZOS)
        shade = Image.new("L", (1, H))
        for y in range(H):
            k = y / (H - 1)
            shade.putpixel((0, y), int(200 * max(0.0, (k - 0.35) / 0.65) ** 1.3))
        img.paste(Image.new("RGB", (W, H), BLACK), (0, 0), shade.resize((W, H)))
        d = ImageDraw.Draw(img)
        base = min(W, H)
        items = []
        for text, scale, color in ((info["타이틀"], 0.19 if W > H else 0.15, YELLOW),
                                   (info["썸네일문구"], 0.13 if W > H else 0.11, WHITE)):
            if not text:
                continue
            f = font(int(base * scale))
            for ln in wrap(d, text, f, W * 0.92):
                items.append((ln, f, color, max(4, int(base * scale * 0.11))))
        sizes = [text_size(d, t, f, s) for t, f, _, s in items]
        gap = int(base * 0.02)
        total = sum(h for _, h in sizes) + gap * (len(items) - 1)
        y = H * (0.93 if W > H else 0.80) - total
        for (t, f, fill, s), (w, h) in zip(items, sizes):
            d.text(((W - w) / 2, y), t, font=f, fill=fill,
                   stroke_width=s, stroke_fill=BLACK, anchor="la")
            y += h + gap
        if sub:
            bp = out_dir / "_badge.png"
            make_badge(bp, sub, W, H)
            b = Image.open(bp)
            b = b.resize((int(b.width * 1.4), int(b.height * 1.4)), Image.LANCZOS)
            m = int(base * 0.04)
            img.paste(b, (m, m), b)
            bp.unlink()
        dest = out_dir / f"{name}_썸네일_{label}.jpg"
        img.save(dest, quality=92)
        results.append(dest)
        print(f"  ✔ {dest}")
    return results


# ================================================================ 자막 타이밍
def _norm(s):
    return re.sub(r"[^0-9A-Za-z가-힣]", "", s)


def load_words(path, offset=0.0):
    """ElevenLabs 단어 타임스탬프 JSON → [{'text','start','end'}] (단어만, 시간 오름차순)"""
    if not path.exists():
        return []
    data = json.loads(read_text(path))
    if isinstance(data, dict):
        data = data.get("words", [])
    out = []
    for w in data:
        if w.get("type", "word") != "word":
            continue
        t = str(w.get("text", "")).strip()
        if not t or t.startswith("["):
            continue
        out.append({"text": t, "start": float(w["start"]) + offset, "end": float(w["end"]) + offset})
    return out


def word_caption_timings(lines, words, total, extend=True):
    """대본 줄을 나레이션 단어 타임스탬프에 맞춰 정확한 (줄, 시작, 끝) 계산. 실패하면 None"""
    out, wi = [], 0
    for ln in lines:
        target = _norm(ln)
        if not target:
            continue
        acc, first, last = "", None, None
        while wi < len(words) and len(acc) < len(target):
            nw = _norm(words[wi]["text"])
            if nw:
                first = words[wi] if first is None else first
                acc += nw
                last = words[wi]
            wi += 1
        if not first or acc != target:
            return None
        out.append([ln, first["start"], last["end"]])
    if not extend:
        return [tuple(x) for x in out]
    for i in range(len(out) - 1):           # 다음 줄 시작 직전까지 표시
        out[i][2] = max(out[i][2], out[i + 1][1] - 0.05)
    if out:
        out[-1][2] = max(out[-1][2], total)
    return [tuple(x) for x in out]


# ================================================================ 연습 영상 보정 (음질 + 얼굴)
FACE_GRADE = ("hqdn3d=2:2:5:5,bilateral=sigmaS=7:sigmaR=0.09:planes=1,"
              "eq=brightness=0.045:contrast=1.07:saturation=1.05:gamma=1.06,"
              "colorbalance=rs=0.03:bs=-0.04:rm=0.05:gm=0.015:bm=-0.04:rh=0.01:bh=-0.02,unsharp=5:5:0.5")
VOICE_EQ = ("highpass=f=90,equalizer=f=250:t=q:w=1:g=-2.5,equalizer=f=3200:t=q:w=1.2:g=2.5,"
            "equalizer=f=9000:t=q:w=1:g=1.5")


def dereverb_wav(inp, out):
    """노래방 울림 줄이기 (WPE). nara_wpe 없으면 False"""
    try:
        import soundfile as sf
        from nara_wpe.wpe import wpe
        from nara_wpe.utils import stft, istft
    except ImportError:
        return False
    y, sr = sf.read(str(inp), always_2d=True)
    size, shift = 1024, 256
    Y = stft(y.T, size=size, shift=shift).transpose(2, 0, 1)
    Z = np.empty_like(Y)
    for f0 in range(0, Y.shape[0], 16):   # 주파수 16개씩 나눠서 (긴 노래도 메모리 적게)
        Z[f0:f0 + 16] = wpe(Y[f0:f0 + 16], taps=16, delay=3, iterations=3, statistics_mode="full")
    z = istft(Z.transpose(1, 2, 0), size=size, shift=shift)[:, :y.shape[0]]
    z = z / (np.abs(z).max() + 1e-9) * min(0.95, float(np.abs(y).max()))
    sf.write(str(out), z.T, sr)
    return True


def enhance_practice(practice, out_dir, audio_fix, face_fix):
    """연습 영상을 보정한 사본을 만들어 그 경로를 돌려줌 (원본은 그대로). 이미 만들어 둔 게 있으면 재사용"""
    out_dir.mkdir(exist_ok=True)
    tag = ("A" if audio_fix else "") + ("V" if face_fix else "")
    out = out_dir / f"_연습_보정{tag}.mp4"
    if out.exists() and out.stat().st_mtime > Path(practice).stat().st_mtime:
        print(f"  (보정해 둔 연습 영상 재사용: {out.name})")
        return out
    args, amap, vmap = ["-i", str(practice)], "0:a?", "0:v"
    if audio_fix:
        raw, wet = out_dir / "_소리_원본.wav", out_dir / "_소리_울림제거.wav"
        run(["ffmpeg", "-y", "-i", str(practice), "-vn", "-ac", "2", "-ar", "44100", str(raw)])
        src = wet if dereverb_wav(raw, wet) else raw
        if src == raw:
            print("  (울림 제거 부품(nara_wpe)이 없어서 음색 보정만 해요)")
        pre = out_dir / "_소리_보정전.wav"
        run(["ffmpeg", "-y", "-i", str(src), "-af", VOICE_EQ, str(pre)])
        I = mean_loudness(pre)
        gain = (-16.0 - I) if I is not None else 0.0
        fixed = out_dir / "_소리_보정.wav"
        run(["ffmpeg", "-y", "-i", str(pre), "-af", f"volume={gain:.2f}dB,alimiter=limit=0.89:attack=5:release=50",
             str(fixed)])
        args += ["-i", str(fixed)]
        amap = "1:a"
    vargs = ["-vf", FACE_GRADE, "-c:v", "libx264", "-preset", "veryfast", "-crf", "17"] if face_fix \
        else ["-c:v", "copy"]
    print(f"  연습 영상 보정 중... ({'음질 ' if audio_fix else ''}{'얼굴' if face_fix else ''})")
    run(["ffmpeg", "-y", *args, "-map", vmap, "-map", amap, *vargs, "-c:a", "aac", "-b:a", "192k",
         "-shortest", str(out)])
    return out


def mean_loudness(path):
    log = subprocess.run(["ffmpeg", "-v", "info", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    m = re.findall(r"^\s+I:\s+([-0-9.]+) LUFS", log, re.M)
    return float(m[-1]) if m else None


# ================================================================ 연습 영상으로 나레이션 화면 만들기
HL_XFADE = 0.6   # 하이라이트 장면끼리 디졸브 길이(초)


SHOT_PATTERN = ("wide", "face", "medium", "close", "face", "medium")   # 장면마다 다른 크기


def build_practice_intro(practice, p_dur, D, highlights, out, lead=2.0, track=None):
    """연습 영상 처음 lead초 + 하이라이트 장면들을 디졸브로 이어 D초 영상.
    track(인물 위치)이 있으면 장면마다 줌을 완전히 다르게(와이드/얼굴/상반신/클로즈업) → 다른 카메라처럼.
    반환: (경로, [(시작, 끝, 얼굴x, 얼굴y, 얼굴높이) 결과 화면 기준 비율])"""
    rest = max(0.0, D - lead)
    cands = sorted(t for t in highlights if t > lead + 1)
    k = max(1, min(len(cands) or 1, round(rest / 4.5)))
    if len(cands) < k:  # 하이라이트가 모자라면 영상 전체에서 고르게
        cands = sorted(set(cands + [p_dur * (i + 1) / (k + 1) for i in range(k)]))
    step = max(1, len(cands) // k)
    picks = cands[::step][:k]
    L = rest / k + HL_XFADE
    clips = [(0.0, lead + HL_XFADE)] + [(min(max(0.0, t - 0.8), max(0.0, p_dur - L)), L) for t in picks]
    _, _ = probe(practice)
    img = grab_frame(practice, 0.5)
    SW, SH = img.size if img else (1920, 1080)
    args, fc, vprev, aprev, acc, faces = [], [], None, None, 0.0, []
    tmpdir = Path(out).parent
    for i, (st, ln) in enumerate(clips):
        frame = ""
        face_out = (0.5, 0.45, 0.2)
        pf = None
        if track:   # 이 장면 안에서 얼굴 찾기 (평소 위치 근처만 인정, 3장면 중앙값) → 없으면 추적값
            ref = person_at(track)
            got = [f for f in (near_person(find_faces(grab_frame(practice, st + ln * q, 960)), ref)
                               for q in (0.3, 0.5, 0.7)) if f]
            pf = tuple(float(np.median([g[j] for g in got])) for j in range(3)) if got \
                else person_at(track, st + ln / 2, win=6)
        if pf:
            fx, fy, fh = (float(v) for v in pf)
            zmin, zmax = person_zoom_range(fh)
            kind = SHOT_PATTERN[i % len(SHOT_PATTERN)]
            Z = {"wide": 1.0, "medium": zmin, "close": (zmin + zmax) / 2, "face": zmax * 0.95}[kind]
            Z = max(1.0, Z)
            cy = fy + (0.0 if kind in ("face", "close") else fh * 0.6)    # 넓은 장면은 가슴 쪽까지
            cw, ch = int(SW / Z) // 2 * 2, int(SH / Z) // 2 * 2          # 장면마다 고정된 크기로 자르기 (빠름)
            cx = int(min(max(fx * SW - cw / 2, 0), SW - cw))
            cyp = int(min(max(cy * SH - ch / 2, 0), SH - ch))
            frame = f"crop={cw}:{ch}:{cx}:{cyp},scale={SW}:{SH}:flags=lanczos," if Z > 1.01 else ""
            x0 = min(max(fx - 0.5 / Z, 0), 1 - 1 / Z)
            y0 = min(max(cy - 0.5 / Z, 0), 1 - 1 / Z)
            face_out = ((fx - x0) * Z, (fy - y0) * Z, fh * Z)
        # 장면마다 따로 만들어 둠 (한꺼번에 하면 확대 영상이 메모리에 쌓여서 멈춤)
        shot = tmpdir / f"_장면{i}.mp4"
        run(["ffmpeg", "-y", "-ss", f"{st:.2f}", "-t", f"{ln:.2f}", "-i", str(practice),
             "-vf", f"{frame}fps={FPS},format=yuv420p", "-af", AF,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "aac", "-b:a", "192k", str(shot)])
        args += ["-i", str(shot)]
        fc.append(f"[{i}:v]setpts=PTS-STARTPTS,settb=AVTB[v{i}]")
        fc.append(f"[{i}:a]asetpts=PTS-STARTPTS[a{i}]")
        t0 = 0.0 if vprev is None else acc - HL_XFADE
        faces.append((t0, t0 + ln, *face_out))
        if vprev is None:
            vprev, aprev, acc = f"v{i}", f"a{i}", ln
        else:
            fc.append(f"[{vprev}][v{i}]xfade=transition=fade:duration={HL_XFADE}:offset={t0:.2f}[vx{i}]")
            fc.append(f"[{aprev}][a{i}]acrossfade=d={HL_XFADE}[ax{i}]")
            vprev, aprev, acc = f"vx{i}", f"ax{i}", acc + ln - HL_XFADE
    run(["ffmpeg", "-y", *args, "-filter_complex", ";".join(fc), "-map", f"[{vprev}]", "-map", f"[{aprev}]",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "192k", str(out)])
    for i in range(len(clips)):
        (tmpdir / f"_장면{i}.mp4").unlink(missing_ok=True)
    return out, faces


# ================================================================ 노래방 가사 자막 (ASS)
KARAOKE_BEFORE = (255, 255, 255)   # 부르기 전 색 (흰색)
KARAOKE_AFTER = (40, 120, 255)     # 부른 부분 색 (파란색)


def _ass_color(rgb, alpha=0):
    r, g, b = rgb
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


def _ass_time(t):
    t = max(0.0, t)
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def lyric_lines(words, max_chars, gap=0.9, max_dur=6.5):
    lines, cur = [], []
    for w in words:
        if cur and (w["start"] - cur[-1]["end"] > gap
                    or sum(len(x["text"]) for x in cur) + len(w["text"]) > max_chars
                    or w["end"] - cur[0]["start"] > max_dur):
            lines.append(cur)
            cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def align_lyrics(lyric_text, words):
    """사용자가 준 가사(줄바꿈 = 화면 한 줄) + 받아쓰기 단어 시간 → 줄마다 [{'text','start','end'}].
    글자 단위로 맞춰 보고, 못 맞춘 글자는 앞뒤 맞은 글자 시간 사이로 채움"""
    import difflib
    # 받아쓰기: 글자마다 시간
    tc, tt = [], []
    for w in words:
        chars = _norm(w["text"])
        n = len(chars)
        for i, ch in enumerate(chars):
            tc.append(ch)
            tt.append((w["start"] + (w["end"] - w["start"]) * i / n,
                       w["start"] + (w["end"] - w["start"]) * (i + 1) / n))
    # 가사: 글자 목록 (어느 줄, 어느 단어인지 기억)
    lines = [ln.split() for ln in lyric_text.splitlines() if ln.strip()]
    lc, owner = [], []
    for li, ln in enumerate(lines):
        for wi, w in enumerate(ln):
            for ch in _norm(w):
                lc.append(ch)
                owner.append((li, wi))
    times = [None] * len(lc)
    sm = difflib.SequenceMatcher(None, lc, tc, autojunk=False)
    for a, b, size in sm.get_matching_blocks():
        if size < 2:   # 한 글자짜리 우연한 일치는 믿지 않음
            continue
        for k in range(size):
            times[a + k] = tt[b + k]
    matched = sum(t is not None for t in times)
    # 못 맞춘 글자 채우기: 같은 줄 안의 맞은 글자를 기준으로, 노래 속도(글자당 RATE초)로 앞뒤에 배치
    RATE = 0.3
    if not any(t is not None for t in times):
        return [], 0.0
    line_of = [li for li, _ in owner]
    idx_by_line = {}
    for i, li in enumerate(line_of):
        idx_by_line.setdefault(li, []).append(i)
    known_all = [i for i, t in enumerate(times) if t is not None]
    for li, idxs in idx_by_line.items():
        kn = [i for i in idxs if times[i] is not None]
        if not kn:   # 줄 전체를 못 맞춤 → 다음 맞은 글자 직전에 끝나게 배치
            nxt = min((k for k in known_all if k > idxs[-1]), default=None)
            prv = max((k for k in known_all if k < idxs[0]), default=None)
            end_t = times[nxt][0] - 0.3 if nxt is not None else times[prv][1] + RATE * len(idxs)
            st0 = end_t - RATE * len(idxs)
            if prv is not None:
                st0 = max(st0, times[prv][1] + 0.1)
            step = (end_t - st0) / len(idxs)
            for k, i in enumerate(idxs):
                times[i] = (st0 + step * k, st0 + step * (k + 1))
            continue
        for i in idxs:
            if times[i] is not None:
                continue
            p_ = max((k for k in kn if k < i), default=None)
            n_ = min((k for k in kn if k > i), default=None)
            if p_ is not None and n_ is not None:      # 줄 안 사이: 고르게
                span = times[n_][0] - times[p_][1]
                st = times[p_][1] + span * (i - p_) / (n_ - p_)
                times[i] = (st, st + min(RATE, span / (n_ - p_)))
            elif n_ is not None:                       # 줄 앞부분: 첫 맞은 글자 바로 앞
                st = times[n_][0] - RATE * (n_ - i)
                times[i] = (st, st + RATE)
            else:                                      # 줄 끝부분: 마지막 맞은 글자 바로 뒤
                st = times[p_][1] + RATE * (i - p_ - 1)
                times[i] = (st, st + RATE)
    out = [[] for _ in lines]
    for (li, wi), t in zip(owner, times):
        row = out[li]
        if row and row[-1]["wi"] == wi:
            row[-1]["end"] = max(row[-1]["end"], t[1])
        else:
            row.append({"wi": wi, "text": lines[li][wi], "start": t[0], "end": t[1]})
    prev_end = -1.0
    for row in out:
        for w in row:
            del w["wi"]
        for w in row:   # 앞 줄과 겹치지 않게, 줄 안에서는 시간 순서대로
            if w["start"] < prev_end + 0.05:
                w["start"] = prev_end + 0.05
            w["end"] = max(w["end"], w["start"] + 0.1)
            prev_end = w["end"]
    return [r for r in out if r], matched / max(1, len(lc))


def make_karaoke_ass(path, words, W, H, lines=None):
    """단어 타임스탬프 → 노래방 자막. 부르는 순서대로 흰색 → 파란색으로 채워짐(\\kf)"""
    size = int(min(W, H) * (0.068 if W > H else 0.06))
    margin_v = int(H * (0.07 if W > H else 0.22))
    head = (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 0\n"
        f"PlayResX: {W}\nPlayResY: {H}\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: K,Malgun Gothic,{size},{_ass_color(KARAOKE_AFTER)},{_ass_color(KARAOKE_BEFORE)},"
        f"&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{max(3, size // 12)},2,2,60,60,{margin_v},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    events = []
    max_chars = 16 if W > H else 10
    lines = lines or lyric_lines(words, max_chars)
    for li, ln in enumerate(lines):
        start = max(ln[0]["start"] - 0.35, lines[li - 1][-1]["end"] + 0.05 if li else 0.0)
        parts, t = [], start
        for w in ln:
            if w["start"] > t:                       # 단어 사이 쉬는 시간
                parts.append(f"{{\\k{int(round((w['start'] - t) * 100))}}}")
            parts.append(f"{{\\kf{max(1, int(round((w['end'] - w['start']) * 100)))}}}{w['text']} ")
            t = w["end"]
        end = ln[-1]["end"] + 0.4
        if li + 1 < len(lines):
            end = min(end, max(ln[-1]["end"] + 0.05, lines[li + 1][0]["start"] - 0.35))
        events.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},K,,0,0,0,,"
                      + "".join(parts).rstrip())
    Path(path).write_text(head + "\n".join(events) + "\n", encoding="utf-8")
    return len(events)


def script_timings(script, files):
    """나레이션 단어 타임스탬프가 있으면 정확하게, 없으면 줄 길이 비례로"""
    lines = [t for t, _ in script]
    if files.get("narr_words"):
        exact = word_caption_timings(lines, files["narr_words"], files["n_dur"])
        if exact and len(exact) == len(lines):
            return exact
        print("  (나레이션 단어 시간과 대본이 달라서 자막 시간은 비례 계산으로 해요)")
    return caption_timings(lines, files["n_dur"])


def caption_timings(lines, total):
    weights = [len(ln.replace(" ", "")) + 3 for ln in lines]
    s = sum(weights)
    t, out = 0.0, []
    for ln, wgt in zip(lines, weights):
        d = total * wgt / s
        out.append((ln, t, t + d))
        t += d
    return out


# ================================================================ ffmpeg
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
       "-pix_fmt", "yuv420p", "-r", str(FPS),
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
       "-video_track_timescale", "30000"]
AF = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"


def cover_filter(src, W, H, out, cx):
    """가로 영상을 세로 화면에 꽉 채우기: 높이에 맞춰 키우고 인물(cx, 0~1 또는 t 식) 중심으로 자름"""
    return (f"{src}scale=-2:{H},crop={W}:{H}:x='clip(({cx})*iw-{W}/2,0,iw-{W})':y=0,"
            f"fps={FPS},setsar=1[{out}]")


def fit_filter(src, W, H, out):
    return (
        f"{src}split=2[bgsrc{out}][fgsrc{out}];"
        f"[bgsrc{out}]scale={W//4}:{H//4}:force_original_aspect_ratio=increase,"
        f"crop={W//4}:{H//4},boxblur=8:2,scale={W}:{H},eq=brightness=-0.12[bg{out}];"
        f"[fgsrc{out}]scale={W}:{H}:force_original_aspect_ratio=decrease[fg{out}];"
        f"[bg{out}][fg{out}]overlay=(W-w)/2:(H-h)/2,fps={FPS},setsar=1[{out}]"
    )


class Graph:
    def __init__(self):
        self.args, self.n = [], 0

    def input(self, *a):
        self.args += list(a)
        self.n += 1
        return self.n - 1


def seg_card(work, name, png, dur, bgm, bgm_start=0.0):
    out = f"{name}.mp4"
    fade = 0.4
    cmd = ["ffmpeg", "-y", "-loop", "1", "-t", str(dur), "-i", png]
    if bgm:
        cmd += ["-ss", f"{bgm_start:.2f}", "-t", str(dur), "-i", str(bgm)]
        af = (f"{AF},volume={BGM_TITLE_VOL},afade=in:d=0.2,"
              f"afade=out:st={dur - 0.6}:d=0.6,apad,atrim=0:{dur}")
    else:
        cmd += ["-f", "lavfi", "-t", str(dur), "-i", "anullsrc=r=48000:cl=stereo"]
        af = AF
    run([*cmd, "-vf", f"fps={FPS},format=yuv420p,fade=in:0:d={fade},"
                      f"fade=out:st={dur - fade}:d={fade},setsar=1",
         "-af", af, "-shortest", *ENC, out], cwd=work)
    return out


def seg_main(work, W, H, files, captions, intro_zooms, intro_sounds, prac_zooms, bgm, orig_vol,
             intro_home, prac_home, prac_caps, lyrics_ass=None, memes=(), prac_panels=()):
    """연습전(나레이션) ~디졸브~ 연습 을 한 번에 렌더링.
    lyrics_ass: 연습 영상에 입힐 노래방 가사 자막 파일(작업 폴더 기준 이름), memes: [(짤 경로, 시작, 길이)]
    intro_sounds: 화면 줌 없이 소리만 나는 이벤트 (예: 마지막 웃음소리)
    *_home: 평소 천천히 줌할 때 중심(얼굴) 위치, prac_caps: 연습 영상 예능 자막"""
    out = "02_main.mp4"
    D = files["n_dur"] + INTRO_TAIL
    P = files["p_dur"]
    g = Graph()
    i_in = g.input("-stream_loop", "-1", "-i", str(files["intro"]))
    i_na = g.input("-i", str(files["narration"]))
    i_pr = g.input("-i", str(files["practice"]))
    i_bg = g.input("-stream_loop", "-1", "-ss", f"{files.get('bgm_start', 3.0):.2f}", "-i", str(bgm)) if bgm else None
    i_pr_silent = None
    if not files["practice_audio"]:
        i_pr_silent = g.input("-f", "lavfi", "-t", f"{P:.2f}", "-i", "anullsrc=r=48000:cl=stereo")
    i_badge = g.input("-i", "badge.png")
    i_badge2 = g.input("-i", "badge2.png")
    cap_idx = [g.input("-i", c["png"]) for c in captions]
    pcap_idx = [g.input("-loop", "1", "-t", f"{c['end'] - c['start']:.2f}", "-i", c["png"]) if c.get("fade")
                else g.input("-i", c["png"]) for c in prac_caps]
    pan_idx = [g.input("-loop", "1", "-t", f"{c['end'] - c['start']:.2f}", "-i", c["png"]) for c in prac_panels]
    isfx = [(g.input("-i", str(e["sfx"])), e["t"], sfx_gain_db(e["sfx"]))
            for e in intro_zooms + intro_sounds if e.get("sfx") and e["t"] < D - 0.3]
    psfx = [(g.input("-i", str(e["sfx"])), e["t"], sfx_gain_db(e["sfx"])) for e in prac_zooms if e.get("sfx")]
    i_bg2 = None
    if bgm and PRACTICE_BGM:   # 연습 구간 배경음악: 나레이션 구간에서 이어지는 위치부터
        blen, _ = probe(bgm)
        i_bg2 = g.input("-stream_loop", "-1", "-ss",
                        f"{(files.get('bgm_start', 3.0) + D) % max(blen - 5.0, 10.0):.2f}", "-i", str(bgm))
    meme_idx = [(g.input("-i", str(m[0])), m[1], m[2]) for m in memes]
    meme_audio = [(idx, st, du) for (idx, st, du), m in zip(meme_idx, memes) if len(m) > 3 and m[3]]

    margin = int(min(W, H) * 0.035)
    fc = []
    # --- 연습전 영상
    cover = W < H and files.get("src_size", (1, 0))[0] > files.get("src_size", (0, 1))[1] and files.get("cover_x")
    if cover:   # 세로 화면: 장면마다 얼굴 위치 기준으로 꽉 채움
        cx = "0.5"
        for t0, t1, fx in reversed(files["cover_x"]["intro"]):
            cx = f"if(between(t,{t0:.2f},{t1:.2f}),{fx:.3f},{cx})"
        fc.append(cover_filter(f"[{i_in}:v]trim=duration={D:.2f},setpts=PTS-STARTPTS,", W, H, "ib", cx))
    else:
        fc.append(fit_filter(f"[{i_in}:v]trim=duration={D:.2f},setpts=PTS-STARTPTS,", W, H, "ib"))
    fc.append(f"[ib]{zoom_filter(intro_zooms, W, H, intro_home, files.get('intro_person'))}null[iz0]")
    zl = "iz0"
    for k, (idx, st, du) in enumerate(meme_idx):   # 웃긴 부분에 짤 영상 끼워 넣기
        fc.append(fit_filter(f"[{idx}:v]trim=duration={du:.2f},setpts=PTS-STARTPTS+{st:.2f}/TB,", W, H, f"mm{k}"))
        fc.append(f"[{zl}][mm{k}]overlay=0:0:eof_action=pass:enable='between(t,{st:.2f},{st + du:.2f})'[iz{k + 1}]")
        zl = f"iz{k + 1}"
    fc.append(f"[{zl}][{i_badge}:v]overlay={margin}:{margin}[ic0]")
    last = "ic0"
    for k, (c, idx) in enumerate(zip(captions, cap_idx)):
        y = f"H-h-{int(H * 0.08)}" if W > H else f"{int(H * 0.68)}"
        fc.append(f"[{last}][{idx}:v]overlay=(W-w)/2:{y}:"
                  f"enable='between(t,{c['start']:.2f},{c['end']:.2f})'[ic{k + 1}]")
        last = f"ic{k + 1}"
    fc.append(f"[{last}]format=yuv420p,settb=AVTB[iv]")
    # --- 연습 영상
    if cover:
        fc.append(cover_filter(f"[{i_pr}:v]setpts=PTS-STARTPTS,", W, H, "pb", f"{files['cover_x']['practice']:.3f}"))
    else:
        fc.append(fit_filter(f"[{i_pr}:v]setpts=PTS-STARTPTS,", W, H, "pb"))
    pz_events = [] if files.get("no_practice_punch") else prac_zooms
    prac_person = None
    if files.get("person_zoom"):
        zmin, zmax, fh_frac = files["person_zoom"]
        sc = (max if cover else min)(W / files["src_size"][0], H / files["src_size"][1])   # 맞춤 후 크기 비율
        fh_px = fh_frac * files["src_size"][1] * sc
        zmin, zmax = person_zoom_range(fh_px / H)
        prac_person = (zmin, zmax, fh_px * 0.6)
    fc.append(f"[pb]{zoom_filter(pz_events, W, H, prac_home, prac_person)}null[pz]")
    fc.append(f"[pz][{i_badge2}:v]overlay={margin}:{margin}[pc0]")
    last = "pc0"
    if lyrics_ass:   # 노래방 가사 자막 (아래쪽). 예능 자막은 위쪽으로 올림
        fc.append(f"[pc0]subtitles={lyrics_ass}[pcl]")
        last = "pcl"
    for k, (c, idx) in enumerate(zip(prac_caps, pcap_idx)):
        if c.get("fade"):   # 말풍선: 천천히 나타났다가 천천히 사라짐
            du = c["end"] - c["start"]
            fd = min(CAP_FADE, du / 3)
            fc.append(f"[{idx}:v]format=rgba,fade=t=in:st=0:d={fd:.2f}:alpha=1,"
                      f"fade=t=out:st={du - fd:.2f}:d={fd:.2f}:alpha=1,"
                      f"setpts=PTS-STARTPTS+{c['start']:.2f}/TB[pcap{k}]")
            x = f"{int(W * 0.07)}" if W > H else "(W-w)/2"
            y = f"{int(H * 0.08)}" if W > H else f"{int(H * 0.14)}"
            fc.append(f"[{last}][pcap{k}]overlay={x}:{y}:eof_action=pass[pc{k + 1}]")
        else:
            if lyrics_ass:
                y = f"{int(H * 0.06)}" if W > H else f"{int(H * 0.12)}"
            else:
                y = f"H-h-{int(H * 0.08)}" if W > H else f"{int(H * 0.68)}"
            fc.append(f"[{last}][{idx}:v]overlay=(W-w)/2:{y}:"
                      f"enable='between(t,{c['start']:.2f},{c['end']:.2f})'[pc{k + 1}]")
        last = f"pc{k + 1}"
    for k, (c, idx) in enumerate(zip(prac_panels, pan_idx)):   # 악보 패널: 지금 치는 부분 (화면 아래)
        du = c["end"] - c["start"]
        fd = min(0.35, du / 3)
        fc.append(f"[{idx}:v]format=rgba,fade=t=in:st=0:d={fd:.2f}:alpha=1,"
                  f"fade=t=out:st={du - fd:.2f}:d={fd:.2f}:alpha=1,"
                  f"setpts=PTS-STARTPTS+{c['start']:.2f}/TB[ppan{k}]")
        y = f"H-h-{int(H * 0.035)}" if W > H else f"H-h-{int(H * 0.11)}"
        fc.append(f"[{last}][ppan{k}]overlay=(W-w)/2:{y}:eof_action=pass[pp{k + 1}]")
        last = f"pp{k + 1}"
    fc.append(f"[{last}]format=yuv420p,settb=AVTB[pv]")
    fc.append(f"[iv][pv]xfade=transition=fade:duration={DISSOLVE}:offset={D - DISSOLVE:.2f},"
              f"format=yuv420p[vout]")

    # --- 연습전 소리: 나레이션 + 배경음악 + 원래소리 + 효과음
    gain = files.get("narr_gain_db", 0.0)
    mix = [f"[{i_na}:a]{AF},volume={gain:.1f}dB,alimiter=limit=0.95,apad,atrim=0:{D:.2f}[na]"]
    labels = ["[na]"]
    if bgm:
        mix.append(f"[{i_bg}:a]{AF},atrim=0:{D:.2f},volume={BGM_UNDER_VOICE},"
                   f"afade=out:st={max(0, D - 1.8):.2f}:d=1.8[bgm]")
        labels.append("[bgm]")
    if files["intro_audio"] and orig_vol > 0:
        mix.append(f"[{i_in}:a]{AF},atrim=0:{D:.2f},volume={orig_vol}[orig]")
        labels.append("[orig]")
    for k, (idx, t, gn) in enumerate(isfx):
        ms = int(t * 1000)
        mix.append(f"[{idx}:a]{AF},volume={gn:.1f}dB,volume={SFX_VOL},adelay={ms}|{ms}[is{k}]")
        labels.append(f"[is{k}]")
    for k, (idx, st, du) in enumerate(meme_audio):   # 짤 소리 (나레이션이 멈춘 사이에 나옴)
        ms = int(st * 1000)
        mix.append(f"[{idx}:a]{AF},atrim=0:{du:.2f},afade=out:st={max(0, du - 0.15):.2f}:d=0.15,"
                   f"adelay={ms}|{ms}[mz{k}]")
        labels.append(f"[mz{k}]")
    mix.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0[ia]")
    # --- 연습 소리 + 효과음
    p_src = f"[{i_pr}:a]" if files["practice_audio"] else f"[{i_pr_silent}:a]"
    mix.append(f"{p_src}{AF},asetpts=PTS-STARTPTS[pa0]")
    plabels = ["[pa0]"]
    if i_bg2 is not None:
        mix.append(f"[{i_bg2}:a]{AF},atrim=0:{P:.2f},volume={BGM_UNDER_PRACTICE},"
                   f"afade=in:d=1.0,afade=out:st={max(0, P - 2.0):.2f}:d=2.0[bgm2]")
        plabels.append("[bgm2]")
    for k, (idx, t, gn) in enumerate(psfx):
        ms = int(t * 1000)
        mix.append(f"[{idx}:a]{AF},volume={gn:.1f}dB,volume={SFX_VOL},adelay={ms}|{ms}[ps{k}]")
        plabels.append(f"[ps{k}]")
    mix.append(f"{''.join(plabels)}amix=inputs={len(plabels)}:duration=first:normalize=0[pa]")
    mix.append(f"[ia][pa]acrossfade=d={DISSOLVE}[aout]")

    graph = ";".join(fc + mix)
    (work / "graph.txt").write_text(graph, encoding="utf-8")  # 문제 생길 때 확인용
    # ffmpeg 버전마다 '파일에서 읽기' 옵션이 달라서(-filter_complex_script는 8.0+에서 삭제) 직접 전달
    run(["ffmpeg", "-y", *g.args, "-filter_complex", graph,
         "-map", "[vout]", "-map", "[aout]", *ENC, out], cwd=work)
    return out


def concat(work, parts, dest):
    (work / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts), encoding="utf-8")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt",
         "-c", "copy", "-movflags", "+faststart", "final.mp4"], cwd=work)
    shutil.move(str(work / "final.mp4"), str(dest))


# ================================================================ 연출 계획
def mean_volume(path, start=None, dur=None):
    cmd = ["ffmpeg", "-v", "info"]
    if start is not None:
        cmd += ["-ss", f"{start:.2f}"]
    if dur is not None:
        cmd += ["-t", f"{dur:.2f}"]
    log = subprocess.run([*cmd, "-i", str(path), "-vn", "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    m = re.search(r"mean_volume: ([-0-9.]+) dB", log)
    return float(m.group(1)) if m else None


def is_off(v):
    return str(v).strip().lower() in ("끄기", "off", "없음", "0", "no")


def compute_highlights(files, info):
    manual = [parse_time(x) for x in info["줌"].split(",")] if info["줌"].strip() else []
    manual = [t for t in manual if t is not None and 0 <= t < files["p_dur"] - 1]
    if manual:
        return sorted(manual)
    try:
        cnt = int(info["줌개수"])
    except ValueError:
        cnt = max(1, min(5, int(files["p_dur"] // 35) + 1))
    return sorted(loud_moments(files["practice"], files["p_dur"], cnt)) if files["practice_audio"] else []


def plan(files, info, script, sfx_lib, rng, highlights):
    """줌/효과음 시점 정하기 (두 화면 비율 공통)"""
    n_dur = files["n_dur"]
    use_sfx = info["효과음"].strip() not in ("끄기", "off", "0", "없음")
    caps = script_timings(script, files) if script else []

    intro = []
    first_sfx = info["첫줄효과음"].strip() in ("켜기", "on")
    for li, ((text, mark), (_, s, _)) in enumerate(zip(script, caps)):
        if not mark:
            continue
        t = s + 0.15
        shot = next((f for f in files.get("intro_faces", []) if f[0] <= t < f[1]), None)
        if shot:
            fx, fy, size = shot[2], shot[3], files.get("src_size", (1920, 1080))
            amt = max(0.0, min(ZOOM_AMOUNT, FACE_MAX_FRAC / max(shot[4], 0.01) - 1.0))
        else:
            fx, fy, size = focus_point(files["intro"], t % max(files["i_dur"], 0.1))
            amt = ZOOM_AMOUNT
        last = (text == script[-1][0])
        intro.append({"t": t, "fx": fx, "fy": fy, "size": size, "amt": amt,
                      "sfx": pick_sfx(sfx_lib, ["boing", "zoom"] if not last else ["zoom", "boing"], rng)
                      if use_sfx and (li > 0 or first_sfx) else None})
    # 마지막 말장난 뒤에 웃음소리
    laugh = None
    if use_sfx and script and sfx_lib.get("laugh"):
        laugh = {"t": max(0.0, n_dur - 0.4), "sfx": rng.choice(sfx_lib["laugh"])}

    prac = []
    for t in highlights:
        fx, fy, size = focus_point(files["practice"], t)
        prac.append({"t": t, "fx": fx, "fy": fy, "size": size,
                     "sfx": pick_sfx(sfx_lib, ["zoom", "boing", "scratch"], rng) if use_sfx else None})
    # 평소 천천히 줌할 때 중심 = 각 영상 가운데쯤 장면의 얼굴
    fx, fy, size = focus_point(files["intro"], files["i_dur"] / 2)
    intro_home = {"fx": fx, "fy": fy, "size": size}
    if files.get("person_zoom"):
        pf = person_at(files["track"])
        prac_home = {"fx": float(pf[0]), "fy": float(pf[1]), "size": files["src_size"]}
    else:
        fx, fy, size = focus_point(files["practice"], files["p_dur"] / 2)
        prac_home = {"fx": fx, "fy": fy, "size": size}
    return {"intro": intro, "laugh": laugh, "prac": prac, "highlights": highlights,
            "intro_home": intro_home, "prac_home": prac_home}


def place(events, W, H):
    out = []
    for e in events:
        px, py = to_base_px(e["fx"], e["fy"], e["size"], W, H)
        out.append({**e, "px": px, "py": py})
    return out


def build(folder, fmt_key, info, files, script, plan_data, bgm, orig_vol, keep):
    W, H = FORMATS[fmt_key]["size"]
    label = FORMATS[fmt_key]["label"]
    intro_ev, laugh, prac_ev = plan_data["intro"], plan_data["laugh"], plan_data["prac"]
    home = lambda e: to_base_px(e["fx"], e["fy"], e["size"], W, H)
    place_fn = place
    sw, sh = files.get("src_size", (1920, 1080))
    if W < H and sw > sh and files.get("cover_x"):
        sc = H / sh

        def cover_px(fx, fy, cx):
            crop_x = min(max(cx * sw * sc - W / 2, 0), sw * sc - W)
            return fx * sw * sc - crop_x, fy * H
        home = lambda e: cover_px(e["fx"], e["fy"], e.get("cx", e["fx"]))
        place_fn = lambda evs, W_, H_: [{**e, "px": cover_px(e["fx"], e["fy"], e["fx"])[0],
                                         "py": e["fy"] * H_} for e in evs]
    out_dir = folder / "완성"
    out_dir.mkdir(exist_ok=True)
    work = out_dir / f"_작업_{fmt_key}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir()

    print(f"\n▶ {label}용 ({W}x{H}) 만드는 중...")
    sub = " · ".join(x for x in (info["종목"], info["곡"]) if x)

    parts = []
    if is_off(info["타이틀카드"]):
        print("  1/4 타이틀 (끔)")
    else:
        print("  1/4 타이틀")
        make_card(work / "title.png", W, H, [
            (info["채널"], 0.045, WHITE), (info["타이틀"], 0.13, YELLOW), (sub, 0.055, WHITE)])
        parts.append(seg_card(work, "01_title", "title.png", 3.0, bgm))

    if is_off(info["배지표시"]):
        for b in ("badge.png", "badge2.png"):
            Image.new("RGBA", (2, 2), (0, 0, 0, 0)).save(work / b)
    else:
        b_top = info["배지위"] or info["채널"]
        b_main = info["배지"] or info["타이틀"]
        make_series_badge(work / "badge.png", b_top, b_main, W, H)
        make_series_badge(work / "badge2.png", b_top,
                          f"{b_main} · {info['연습라벨']}" if info["연습라벨"] else b_main, W, H)
    lyrics_ass = None
    if files.get("lyrics_words"):
        n = make_karaoke_ass(work / "lyrics.ass", files["lyrics_words"], W, H, files.get("lyrics_lines"))
        lyrics_ass = "lyrics.ass"
        print(f"  노래방 가사 자막 {n}줄")

    print(f"  2/4 나레이션 구간 (줌 {len(intro_ev)}번) ~디졸브~ 연습 구간 (줌 {len(prac_ev)}번)")
    captions = []
    for i, (text, s, e) in enumerate(script_timings(script, files) if script else []):
        if i == 0 and is_off(info["첫줄자막"]):
            continue
        png = f"cap_{i:02d}.png"
        for ws, we in files.get("meme_windows", []):
            if s < ws < e:
                e = ws - 0.02
        make_caption(work / png, text, W, H)
        captions.append({"png": png, "start": s, "end": e})
    prac_caps = []
    for i, (s, e, text) in enumerate(plan_data["prac_caps"]):
        png = f"pcap_{i:02d}.png"
        if info["자막스타일"].strip() == "말풍선":
            make_bubble_caption(work / png, text, W, H)
            prac_caps.append({"png": png, "start": s, "end": e, "fade": True})
        else:
            make_fun_caption(work / png, text, W, H)
            prac_caps.append({"png": png, "start": s, "end": e})
    prac_panels = []
    for i, (a, b, img) in enumerate(plan_data.get("panels", [])):
        make_panel(img, work / f"panel_{i:02d}.png", W, H)
        prac_panels.append({"png": f"panel_{i:02d}.png", "start": a, "end": b})
    parts.append(seg_main(work, W, H, files, captions, place_fn(intro_ev, W, H),
                          [laugh] if laugh else [], place_fn(prac_ev, W, H), bgm, orig_vol,
                          home(plan_data["intro_home"]), home(plan_data["prac_home"]), prac_caps,
                          lyrics_ass, plan_data.get("memes", ()), prac_panels))

    print("  3/4 엔딩")
    make_card(work / "ending.png", W, H, [
        (info["엔딩1"], 0.1, YELLOW), (info["엔딩2"], 0.055, WHITE)])
    parts.append(seg_card(work, "03_ending", "ending.png", 3.0, bgm, 10.0))

    print("  4/4 합치기")
    name = f"{info['회차']}일차" if info["회차"] else folder.name
    dest = out_dir / f"{name}_{label}.mp4"
    concat(work, parts, dest)
    if not keep:
        shutil.rmtree(work, ignore_errors=True)
    total, _ = probe(dest)
    print(f"  ✔ 완료: {dest}  ({total:.0f}초)")
    if fmt_key == "shorts" and total > 180:
        print("  ⚠ 3분이 넘어요. 쇼츠/릴스는 3분 이하만 올라가요.")
    return dest


# ================================================================ 쇼츠 (짧게 자르기)
def make_short_variant(files, plan_data, out_dir, length, force_start=None):
    """나레이션 + 노래 중 가장 신나는 구간 → 총 length초 이내. (새 files, 새 plan, 노래 시작초)"""
    D = files["n_dur"] + INTRO_TAIL
    L = max(10.0, length - (D - DISSOLVE) - 3.0)
    if L >= files["p_dur"] - 1 and force_start is None:
        return files, plan_data, 0.0
    env = audio_envelope(files["practice"], 1.0)
    if files.get("lyrics_lines"):
        starts = [max(0.0, ln[0]["start"] - 0.4) for ln in files["lyrics_lines"]]
    else:
        starts = [float(t) for t in range(0, int(files["p_dur"] - L))]
    starts = [t for t in starts if t + L <= files["p_dur"] - 0.5] or [0.0]
    score = lambda t: sum(env[int(t):int(t + L)]) / max(1, len(env[int(t):int(t + L)]))
    st = force_start if force_start is not None else max(starts, key=score)
    clip = out_dir / f"_쇼츠_노래구간_{int(st)}.mp4"
    run(["ffmpeg", "-y", "-ss", f"{st:.2f}", "-t", f"{L:.2f}", "-i", str(files["practice"]),
         "-af", f"afade=out:st={max(0, L - 1.5):.2f}:d=1.5", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "17", "-c:a", "aac", "-b:a", "192k", str(clip)])
    inside = lambda t0, t1: st <= t0 and t1 <= st + L

    f2 = dict(files, practice=clip, p_dur=L, practice_audio=True)
    if files.get("lyrics_words"):
        f2["lyrics_words"] = [{**w, "start": w["start"] - st, "end": w["end"] - st}
                              for w in files["lyrics_words"] if inside(w["start"], w["end"])]
    if files.get("lyrics_lines"):
        f2["lyrics_lines"] = [[{**w, "start": w["start"] - st, "end": w["end"] - st} for w in ln]
                              for ln in files["lyrics_lines"] if inside(ln[0]["start"], ln[-1]["end"])]
    if files.get("track"):
        f2["track"] = [(t - st, *rest) for t, *rest in files["track"]]
    p2 = dict(plan_data)
    p2["prac"] = [{**e, "t": e["t"] - st} for e in plan_data["prac"] if inside(e["t"], e["t"] + 1.0)]
    caps = [(a - st, b - st, txt) for a, b, txt in plan_data["prac_caps"] if inside(a, a + 1.0)]
    p2["prac_caps"] = [(a, min(b, L - 0.3), txt) for a, b, txt in caps]
    pans = []
    for a, b, img in plan_data.get("panels", []):
        a2, b2 = max(a, st) - st, min(b, st + L - 0.3) - st
        if b2 - a2 > 1.0:
            pans.append((a2, b2, img))
    p2["panels"] = pans
    return f2, p2, st


# ================================================================ 노래 하이라이트 쇼츠
def pick_song_windows(files, count, L, exclude=()):
    """노래에서 가장 신나는 구간 count개 (서로, 그리고 exclude와 안 겹치게, 가사 줄 시작에 맞춤)"""
    env = audio_envelope(files["practice"], 1.0)
    if files.get("lyrics_lines"):
        starts = [max(0.0, ln[0]["start"] - 0.4) for ln in files["lyrics_lines"]]
    else:
        starts = [float(t) for t in range(0, int(files["p_dur"]))]
    starts = [t for t in starts if t + L <= files["p_dur"] - 0.5]
    score = lambda t: sum(env[int(t):int(t + L)]) / max(1, len(env[int(t):int(t + L)]))
    taken = list(exclude)
    out = []
    for t in sorted(starts, key=score, reverse=True):
        if all(t + L <= a or t >= b for a, b in taken):
            out.append(t)
            taken.append((t, t + L))
        if len(out) >= count:
            break
    return sorted(out)


def seg_practice_only(work, W, H, files, prac_caps, lyrics_ass, sfx_events, prac_home, out="02_song.mp4", bgm=None,
                      panels=()):
    """노래 구간만 렌더링 (세로 꽉 채움/인물 줌/가사/말풍선/효과음) — seg_main의 노래 부분과 같은 모양"""
    g = Graph()
    i_pr = g.input("-i", str(files["practice"]))
    pcap_idx = [g.input("-loop", "1", "-t", f"{c['end'] - c['start']:.2f}", "-i", c["png"]) for c in prac_caps]
    pan_idx = [g.input("-loop", "1", "-t", f"{c['end'] - c['start']:.2f}", "-i", c["png"]) for c in panels]
    sfx = [(g.input("-i", str(e["sfx"])), e["t"], sfx_gain_db(e["sfx"])) for e in sfx_events if e.get("sfx")]
    i_bg2 = None
    if bgm and PRACTICE_BGM:
        blen, _ = probe(bgm)
        i_bg2 = g.input("-stream_loop", "-1", "-ss", f"{min(10.0, max(blen - 5.0, 0)):.2f}", "-i", str(bgm))
    cover = W < H and files["src_size"][0] > files["src_size"][1] and files.get("cover_x")
    fc = []
    if cover:
        fc.append(cover_filter(f"[{i_pr}:v]setpts=PTS-STARTPTS,", W, H, "pb", f"{files['cover_x']['practice']:.3f}"))
    else:
        fc.append(fit_filter(f"[{i_pr}:v]setpts=PTS-STARTPTS,", W, H, "pb"))
    person = None
    if files.get("person_zoom"):
        sc = (max if cover else min)(W / files["src_size"][0], H / files["src_size"][1])
        fh_px = files["person_zoom"][2] * files["src_size"][1] * sc
        zmin, zmax = person_zoom_range(fh_px / H)
        person = (zmin, zmax, fh_px * 0.6)
    fc.append(f"[pb]{zoom_filter([], W, H, prac_home, person)}null[pz]")
    last = "pz"
    if lyrics_ass:
        fc.append(f"[pz]subtitles={lyrics_ass}[pl]")
        last = "pl"
    for k, (c, idx) in enumerate(zip(prac_caps, pcap_idx)):
        du = c["end"] - c["start"]
        fd = min(CAP_FADE, du / 3)
        fc.append(f"[{idx}:v]format=rgba,fade=t=in:st=0:d={fd:.2f}:alpha=1,"
                  f"fade=t=out:st={du - fd:.2f}:d={fd:.2f}:alpha=1,setpts=PTS-STARTPTS+{c['start']:.2f}/TB[pcap{k}]")
        x = f"{int(W * 0.07)}" if W > H else "(W-w)/2"
        y = f"{int(H * 0.08)}" if W > H else f"{int(H * 0.14)}"
        fc.append(f"[{last}][pcap{k}]overlay={x}:{y}:eof_action=pass[pc{k}]")
        last = f"pc{k}"
    for k, (c, idx) in enumerate(zip(panels, pan_idx)):
        du = c["end"] - c["start"]
        fd = min(0.35, du / 3)
        fc.append(f"[{idx}:v]format=rgba,fade=t=in:st=0:d={fd:.2f}:alpha=1,"
                  f"fade=t=out:st={du - fd:.2f}:d={fd:.2f}:alpha=1,setpts=PTS-STARTPTS+{c['start']:.2f}/TB[ppan{k}]")
        y = f"H-h-{int(H * 0.035)}" if W > H else f"H-h-{int(H * 0.11)}"
        fc.append(f"[{last}][ppan{k}]overlay=(W-w)/2:{y}:eof_action=pass[pp{k}]")
        last = f"pp{k}"
    fc.append(f"[{last}]fade=t=in:st=0:d=0.4,format=yuv420p[vout]")
    labels = ["[pa0]"]
    fc.append(f"[{i_pr}:a]{AF},asetpts=PTS-STARTPTS,afade=t=in:d=0.3[pa0]")
    if i_bg2 is not None:
        Lp = files["p_dur"]
        fc.append(f"[{i_bg2}:a]{AF},atrim=0:{Lp:.2f},volume={BGM_UNDER_PRACTICE},"
                  f"afade=in:d=1.0,afade=out:st={max(0, Lp - 2.0):.2f}:d=2.0[bgm2]")
        labels.append("[bgm2]")
    for k, (idx, t, gn) in enumerate(sfx):
        ms = int(t * 1000)
        fc.append(f"[{idx}:a]{AF},volume={gn:.1f}dB,volume={SFX_VOL},adelay={ms}|{ms}[ps{k}]")
        labels.append(f"[ps{k}]")
    fc.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0[aout]")
    run(["ffmpeg", "-y", *g.args, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
         *ENC, out], cwd=work)
    return out


def build_highlight_shorts(folder, info, files, plan_data, bgm, exclude=()):
    """노래 하이라이트만으로 된 세로 쇼츠 N개 → 경로 목록"""
    n = int(info["하이라이트쇼츠"] or 0)
    L = float(info["하이라이트길이"] or 55)
    W, H = FORMATS["shorts"]["size"]
    out_dir = folder / "완성"
    name = f"{info['회차']}일차" if info["회차"] else folder.name
    results = []
    for k, st in enumerate(pick_song_windows(files, n, L, exclude), start=1):
        print(f"\n▶ 하이라이트 쇼츠 {k}: 노래 {int(st // 60)}:{st % 60:04.1f}부터 {L:.0f}초")
        f2, p2, _ = make_short_variant(dict(files), plan_data, out_dir, L + (files["n_dur"] + INTRO_TAIL - DISSOLVE) + 3.0,
                                       force_start=st)
        work = out_dir / f"_작업_하이라이트{k}"
        if work.exists():
            shutil.rmtree(work)
        work.mkdir()
        lyr = None
        if f2.get("lyrics_words"):
            make_karaoke_ass(work / "lyrics.ass", f2["lyrics_words"], W, H, f2.get("lyrics_lines"))
            lyr = "lyrics.ass"
        caps = []
        for i, (a, b, text) in enumerate(p2["prac_caps"]):
            png = f"pcap_{i:02d}.png"
            make_bubble_caption(work / png, text, W, H)
            caps.append({"png": png, "start": a, "end": b})
        sw, sh = f2["src_size"]
        sc = H / sh if (sw > sh and f2.get("cover_x")) else min(W / sw, H / sh)
        cx = f2.get("cover_x", {}).get("practice", 0.5)
        pf = person_at(f2["track"]) if f2.get("track") else (0.5, 0.42, 0.2)
        crop_x = min(max(cx * sw * sc - W / 2, 0), sw * sc - W) if f2.get("cover_x") else 0
        home = (float(pf[0]) * sw * sc - crop_x, float(pf[1]) * H)
        pans = []
        for i, (a, b, img) in enumerate(p2.get("panels", [])):
            make_panel(img, work / f"panel_{i:02d}.png", W, H)
            pans.append({"png": f"panel_{i:02d}.png", "start": a, "end": b})
        parts = [seg_practice_only(work, W, H, f2, caps, lyr, p2["prac"], home, bgm=bgm, panels=pans)]
        make_card(work / "ending.png", W, H, [(info["엔딩1"], 0.1, YELLOW), (info["엔딩2"], 0.055, WHITE)])
        parts.append(seg_card(work, "03_ending", "ending.png", 3.0, bgm, 10.0))
        dest = out_dir / f"{name}_쇼츠_하이라이트{k}.mp4"
        concat(work, parts, dest)
        shutil.rmtree(work, ignore_errors=True)
        total, _ = probe(dest)
        print(f"  ✔ 완료: {dest}  ({total:.0f}초)")
        results.append(dest)
    return results


# ================================================================ 메인
def speed_first_line(narration, factor, out_dir, cut=None):
    """나레이션 첫 줄만 factor배 빠르게 → (새 파일, 자른 지점). 원본은 두고 완성 폴더에 새로 만듦.
    cut(초)을 모르면 첫 번째 쉼을 찾아서 자름"""
    if cut is not None:
        return _speed_cut(narration, factor, out_dir, cut), cut
    log = subprocess.run(["ffmpeg", "-v", "info", "-i", str(narration), "-af",
                          "silencedetect=noise=-35dB:d=0.25", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", log)]
    pause = next(((s, e) for s, e in zip(starts, ends) if s > 0.5), None)
    if not pause or pause[0] > 4.0:
        print("  (첫 줄 끝을 못 찾아서 첫마디 속도는 그대로 둬요)")
        return narration, None
    cut = (pause[0] + pause[1]) / 2
    return _speed_cut(narration, factor, out_dir, cut), cut


def _speed_cut(narration, factor, out_dir, cut):
    out_dir.mkdir(exist_ok=True)
    out = out_dir / "_나레이션_첫마디가공.mp3"
    run(["ffmpeg", "-y", "-i", str(narration), "-filter_complex",
         f"[0:a]asplit=2[a][b];[a]atrim=0:{cut:.3f},asetpts=PTS-STARTPTS,atempo={factor}[h];"
         f"[b]atrim=start={cut:.3f},asetpts=PTS-STARTPTS[t];[h][t]concat=n=2:v=0:a=1[o]",
         "-map", "[o]", "-c:a", "libmp3lame", "-b:a", "192k", str(out)])
    print(f"  첫마디 {factor}배 빠르게 (0~{cut:.2f}초 구간)")
    return out


def choose_bgm(info):
    if is_off(info["배경음악"]) or not BGM_DIR.exists():
        return None
    songs = sorted(p for p in BGM_DIR.iterdir() if p.suffix.lower() in AUDIO_EXTS)
    if not songs:
        return None
    if info["배경음악"]:
        for p in songs:
            if p.name == info["배경음악"] or p.stem == info["배경음악"]:
                return p
    try:
        n = int(info["회차"])
    except ValueError:
        n = 0
    return songs[n % len(songs)]


def main():
    ap = argparse.ArgumentParser(description="세컨드라이프 연습 영상 자동 편집기 v2")
    ap.add_argument("folder", help="에피소드 폴더")
    ap.add_argument("--only", choices=list(FORMATS), help="한 가지 버전만 만들기")
    ap.add_argument("--orig-volume", type=float, default=0.12,
                    help="나레이션 중 연습전 영상 원래 소리 크기 (0~1, 기본 0.12)")
    ap.add_argument("--keep-temp", action="store_true", help="중간 파일 남기기")
    ap.add_argument("--thumb-only", action="store_true", help="썸네일만 다시 만들기")
    ap.add_argument("--highlights-only", action="store_true", help="노래 하이라이트 쇼츠만 만들기")
    args = ap.parse_args()

    check_tools()
    folder = Path(args.folder.strip('"')).resolve()
    if not folder.is_dir():
        die(f"폴더를 찾을 수 없어요: {folder}")

    info = read_info(folder)
    use_practice_intro = info["나레이션화면"].strip() == "연습"
    intro = None if use_practice_intro else find_file(folder, "연습전", VIDEO_EXTS)
    narration = find_file(folder, "나레이션", AUDIO_EXTS)
    practice = find_file(folder, "연습", VIDEO_EXTS)
    script = read_script(folder)
    narr_words = load_words(folder / "나레이션_단어.json")
    try:
        first_speed = float(info["첫마디속도"] or 1.0)
    except ValueError:
        first_speed = 1.0
    if first_speed != 1.0:
        cut = None
        if narr_words and script:   # 단어 시간이 있으면 첫 줄 끝을 정확히 앎
            t1 = word_caption_timings([script[0][0]], narr_words, 0)
            nxt = [w["start"] for w in narr_words if t1 and w["start"] > t1[0][2]]
            if t1 and nxt:
                cut = (t1[0][2] + nxt[0]) / 2
        narration, cut = speed_first_line(narration, first_speed, folder / "완성", cut)
        if cut is not None:
            shift = cut - cut / first_speed
            for w in narr_words:
                for k in ("start", "end"):
                    w[k] = w[k] / first_speed if w[k] <= cut else w[k] - shift

    meme_plan = []
    marks = read_meme_marks(folder)
    if marks and script:
        if not narr_words:
            print("  (짤 표시가 있지만 나레이션_단어.json 이 없어서 짤은 넣지 않아요)")
        else:
            ends = word_caption_timings([t for t, _ in script], narr_words, 0, extend=False) or []
            inserts = []
            for li, name in sorted(marks.items()):
                mp = find_meme(name, folder)
                if not mp or li >= len(ends):
                    print(f"  (짤 '{name}' 을 못 찾았어요)")
                    continue
                md, ma = probe(mp)
                inserts.append((quiet_cut(narration, narr_words, ends[li][2]), mp, min(md, MEME_MAX), ma))
            if inserts:
                narration, narr_words, meme_plan = insert_meme_pauses(narration, narr_words, inserts,
                                                                      folder / "완성")
                for m, st, du, _ in meme_plan:
                    print(f"  짤: {m.stem} ({st:.1f}초부터 {du:.1f}초, 나레이션 잠깐 멈춤)")
    fname = info["자막글꼴"].strip()
    if fname:
        fp = FONT_DIR / NAMED_FONTS.get(fname, fname)
        fp = fp if fp.exists() else Path(fname)
        CAPTION_STYLE["font"] = fp if fp.exists() else None
        if not CAPTION_STYLE["font"]:
            print(f"  (자막 글꼴 '{fname}' 을 못 찾아서 기본 글꼴로 해요)")
    if info["자막색"].strip():
        CAPTION_STYLE["color"] = NAMED_COLORS.get(info["자막색"].strip(), YELLOW)

    audio_fix, face_fix = info["음질개선"].strip() == "켜기", info["얼굴보정"].strip() == "켜기"
    if audio_fix or face_fix:
        practice = enhance_practice(practice, folder / "완성", audio_fix, face_fix)

    n_dur, _ = probe(narration)
    p_dur, practice_audio = probe(practice)
    files = dict(narration=narration, n_dur=n_dur, practice=practice,
                 practice_audio=practice_audio, p_dur=p_dur, narr_words=narr_words,
                 lyrics_words=load_words(folder / "가사자막.json"),
                 meme_plan=meme_plan, meme_windows=[(st, st + du) for _, st, du, _ in meme_plan],
                 bgm_start=0.0 if is_off(info["타이틀카드"]) else 3.0)
    if files["lyrics_words"] and (folder / "가사.txt").exists():
        files["lyrics_lines"], ratio = align_lyrics(read_text(folder / "가사.txt"), files["lyrics_words"])
        print(f"  가사.txt 를 받아쓰기 시간에 맞춤: {len(files['lyrics_lines'])}줄, 글자 일치 {ratio:.0%}")
    highlights = compute_highlights(files, info)
    sample = grab_frame(practice, min(1.0, p_dur / 2))
    files["src_size"] = sample.size if sample else (1920, 1080)
    track = None
    if info["인물줌"].strip() == "켜기":
        global FORCED_PERSON
        _ov = info.get("인물위치", "").strip()
        if _ov:
            FORCED_PERSON = tuple(float(v) for v in _ov.split(","))
            track = [(float(t), *FORCED_PERSON) for t in range(0, int(p_dur) + 1, 3)]
        else:
            track = person_track(practice, p_dur)
        pf = person_at(track)
        if pf:
            files["track"] = track
            files["person_zoom"] = (*person_zoom_range(float(pf[2])), float(pf[2]))
            print(f"  인물 줌: 얼굴 {len(track)}곳에서 찾음 → 상반신 {files['person_zoom'][0]:.2f}배 ~ 얼굴 {files['person_zoom'][1]:.2f}배")
        else:
            print("  (얼굴을 못 찾아서 인물 줌은 쓰지 않아요)")
    files["no_practice_punch"] = is_off(info["연습펀치줌"])
    if use_practice_intro:
        print("▶ 나레이션 화면: 연습 영상 처음 2초 + 하이라이트 디졸브" + (" (장면마다 다른 줌)" if track else ""))
        (folder / "완성").mkdir(exist_ok=True)
        intro, faces = build_practice_intro(practice, p_dur, n_dur + INTRO_TAIL, highlights,
                                            folder / "완성" / "_나레이션화면.mp4", track=track)
        if track:
            files["intro_faces"] = faces
            files["intro_person"] = (1.0, 1.0, 0.0)   # 장면이 이미 각각 다른 크기 → 추가 줌 없음
    i_dur, intro_audio = probe(intro)
    files.update(intro=intro, intro_audio=intro_audio, i_dur=i_dur)
    if use_practice_intro and practice_audio:
        # 나레이션이 노래보다 너무 작으면 끝나고 노래가 나올 때 소리가 확 커짐 → 노래 크기 근처로 맞춤
        nv, pv = mean_volume(narration), mean_volume(practice)
        if nv is not None and pv is not None:
            files["narr_gain_db"] = max(0.0, min(10.0, (pv - 2.0) - nv))
            print(f"  나레이션 크기 +{files['narr_gain_db']:.1f}dB (노래 크기에 맞춤)")
    if info["나레이션중원본소리"].strip():
        args.orig_volume = float(info["나레이션중원본소리"])

    global PRACTICE_BGM
    PRACTICE_BGM = info["연습배경음악"].strip() in ("켜기", "on")
    rng = random.Random(info["회차"] or folder.name)
    sfx_lib = sfx_library()
    bgm = choose_bgm(info)

    print(f"■ {folder.name}: {info['타이틀']} / 나레이션 {n_dur:.1f}초 / 연습 {p_dur:.0f}초 / 자막 {len(script)}줄")
    print(f"  얼굴 인식: {'켜짐' if face_detector() else '꺼짐 (opencv 없음 → 화면 가운데 기준)'}")
    print(f"  배경음악: {bgm.name if bgm else '없음'}")
    print(f"  나레이션 자막 시간: {'단어 타임스탬프(정확)' if narr_words else '줄 길이 비례(대략)'}"
          f" / 노래방 가사: {'있음' if files['lyrics_words'] else '없음'}")
    print(f"  효과음: {sum(len(v) for v in sfx_lib.values())}개" if sfx_lib else "  효과음: 없음 (효과음 폴더 비어 있음)")

    print("\n▶ 연출 분석 중... (하이라이트, 얼굴 위치)")
    plan_data = plan(files, info, script, sfx_lib, rng, highlights)
    plan_data["memes"] = files.get("meme_plan", [])
    if plan_data["memes"] and plan_data["laugh"]:
        m_end = max(st + du for _, st, du, _ in plan_data["memes"])
        if m_end >= files["n_dur"] - 1.0:   # 짤이 마지막을 장식하면 웃음소리는 빼서 짤 대사와 안 겹치게
            plan_data["laugh"] = None
    hl = plan_data["highlights"]
    fmt = lambda t: f"{int(t // 60)}:{t % 60:04.1f}"
    print(f"  나레이션 줌: {len(plan_data['intro'])}번 / 연습 하이라이트: "
          + (", ".join(fmt(t) for t in hl) or "없음"))
    plan_data["prac_caps"] = schedule_practice_captions(
        read_practice_captions(folder), hl, files["p_dur"])
    plan_data["panels"] = read_score_panels(folder)
    if plan_data["panels"]:
        print(f"  악보 패널: {len(plan_data['panels'])}개")
    if plan_data["prac_caps"]:
        print("  연습 자막: " + " / ".join(f"{fmt(s)} {t}" for s, _, t in plan_data["prac_caps"]))
    else:
        print("  연습 자막: 없음 (연습자막.txt 없음)")

    make_thumbnails(folder, info, files, hl)
    if args.thumb_only:
        print("\n썸네일 완료!")
        return

    # 세로 화면은 인물 기준으로 꽉 채워 자름 (나레이션 장면별 얼굴 위치, 노래 구간은 평소 위치)
    if files.get("track"):
        files["cover_x"] = {"intro": [(a, b, x) for a, b, x, *_ in files.get("intro_faces", [])],
                            "practice": float(person_at(files["track"])[0])}
    summary_win = []
    if info["쇼츠길이"].strip():   # 요약 쇼츠가 쓰는 노래 구간 (하이라이트 쇼츠와 안 겹치게)
        L0 = max(10.0, float(info["쇼츠길이"]) - (files["n_dur"] + INTRO_TAIL - DISSOLVE) - 3.0)
        env = audio_envelope(files["practice"], 1.0)
        st0 = pick_song_windows(files, 1, L0)
        summary_win = [(st0[0], st0[0] + L0)] if st0 else []
    if args.highlights_only:
        build_highlight_shorts(folder, info, files, plan_data, bgm, summary_win)
        return
    targets = [args.only] if args.only else list(FORMATS)
    results = []
    for k in targets:
        f_k, p_k = files, plan_data
        if k == "shorts" and info["쇼츠길이"].strip():
            f_k, p_k, st = make_short_variant(files, plan_data, folder / "완성", float(info["쇼츠길이"]))
            if f_k is not files:
                print(f"\n▶ 쇼츠: 노래 {int(st // 60)}:{st % 60:04.1f}부터 {f_k['p_dur']:.0f}초 사용")
        results.append(build(folder, k, info, f_k, script, p_k, bgm, args.orig_volume, args.keep_temp))
    if info["하이라이트쇼츠"].strip() and (not args.only or args.only == "shorts"):
        results += build_highlight_shorts(folder, info, files, plan_data, bgm, summary_win)
    print("\n모두 완료! 결과 폴더:", results[0].parent)


if __name__ == "__main__":
    main()
