# -*- coding: utf-8 -*-
"""
VN(폰 편집 앱)용 회차 부품 만들기 (가로 1920x1080)
  01_타이틀.mp4        3초 타이틀 카드
  02_자막_크로마키.mp4  초록 배경 자막 (VN에서 PIP + 크로마키)
  03_엔딩.mp4          3초 엔딩 카드
사용: python make_vn_assets.py <회차폴더> <나레이션 길이(초)>
회차폴더에는 정보.txt, 대본.txt 가 있어야 함 (make_video.py와 같은 형식)
"""
import sys
from pathlib import Path

from PIL import Image

import make_video as mv

W, H = 1920, 1080
GREEN = (0, 255, 0)


def still_video(png, dur, out, fade=True):
    vf = f"fps={mv.FPS},format=yuv420p,setsar=1"
    if fade:
        vf += f",fade=in:0:d=0.4,fade=out:st={dur - 0.4}:d=0.4"
    mv.run(["ffmpeg", "-y", "-loop", "1", "-t", str(dur), "-i", str(png),
            "-f", "lavfi", "-t", str(dur), "-i", "anullsrc=r=48000:cl=stereo",
            "-vf", vf, "-shortest", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-c:a", "aac", "-movflags", "+faststart", str(out)])


def main():
    folder = Path(sys.argv[1]).resolve()
    n_dur = float(sys.argv[2])
    info = mv.read_info(folder)
    lines = [t for t, _ in mv.read_script(folder)]
    out = folder / "VN"
    tmp = out / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    name = f"{info['회차']}일차"
    sub = " · ".join(x for x in (info["종목"], info["곡"]) if x)

    # 1. 타이틀
    mv.make_card(tmp / "title.png", W, H, [
        (info["채널"], 0.045, mv.WHITE), (info["타이틀"], 0.13, mv.YELLOW), (sub, 0.055, mv.WHITE)])
    still_video(tmp / "title.png", 3.0, out / f"01_{name}_타이틀.mp4")

    # 2. 자막 (초록 배경, 줄마다 한 장면)
    badge_text = " · ".join(x for x in (f"{info['회차']}일차", info["종목"]) if x)
    mv.make_badge(tmp / "badge.png", badge_text, W, H)
    badge = Image.open(tmp / "badge.png")
    margin = int(min(W, H) * 0.035)
    concat = []
    for i, (text, s, e) in enumerate(mv.caption_timings(lines, n_dur)):
        cap_png = tmp / f"cap{i:02d}.png"
        cw, ch = mv.make_caption(cap_png, text, W, H)
        frame = Image.new("RGB", (W, H), GREEN)
        frame.paste(badge, (margin, margin), badge)
        cap = Image.open(cap_png)
        frame.paste(cap, ((W - cw) // 2, H - ch - int(H * 0.08)), cap)
        fp = tmp / f"frame{i:02d}.png"
        frame.save(fp)
        concat.append(f"file '{fp.name}'\nduration {e - s:.3f}\n")
    concat.append(f"file '{fp.name}'\n")  # 마지막 프레임 유지용
    (tmp / "list.txt").write_text("".join(concat), encoding="utf-8")
    mv.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt",
            "-vf", f"fps={mv.FPS},format=yuv420p", "-t", f"{n_dur:.2f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-an",
            "-movflags", "+faststart", str((out / f"02_{name}_자막_크로마키.mp4").resolve())],
           cwd=tmp)

    # 3. 엔딩
    mv.make_card(tmp / "ending.png", W, H, [
        (info["엔딩1"], 0.1, mv.YELLOW), (info["엔딩2"], 0.055, mv.WHITE)])
    still_video(tmp / "ending.png", 3.0, out / f"03_{name}_엔딩.mp4")

    for p in tmp.iterdir():
        p.unlink()
    tmp.rmdir()
    for p in sorted(out.iterdir()):
        dur, _ = mv.probe(p)
        print(f"{p.name}  {dur:.1f}초  {p.stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
