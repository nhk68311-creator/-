"""클립계획.json 대로 연습 영상을 잘라 디졸브로 이어붙이고, 연습자막.txt / 연습악보.txt(컷 영상 기준 시간)를 쓴다
사용: python cut_highlights.py <원본 연습.mp4> <클립계획.json> <회차 폴더>"""
import sys, json, subprocess
from pathlib import Path
src, plan, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
P = json.loads(plan.read_text(encoding="utf-8"))
xf, clips = P["xfade"], P["clips"]
args, fc = ["ffmpeg", "-y"], []
for k, c in enumerate(clips):
    args += ["-ss", f"{c['src']:.2f}", "-t", f"{c['dur'] + (xf if k < len(clips) - 1 else 0):.2f}", "-i", str(src)]
n = len(clips)
for k in range(n):
    fc.append(f"[{k}:v]setpts=PTS-STARTPTS,fps=30,format=yuv420p[v{k}];[{k}:a]asetpts=PTS-STARTPTS[a{k}]")
# 시작 시간(컷 기준)
starts, t = [], 0.0
for c in clips:
    starts.append(t); t += c["dur"]
vl, al = "v0", "a0"
for k in range(1, n):
    off = starts[k]
    fc.append(f"[{vl}][v{k}]xfade=transition=fade:duration={xf}:offset={off - xf * 0:.2f}[vx{k}]")
    fc.append(f"[{al}][a{k}]acrossfade=d={xf}[ax{k}]")
    vl, al = f"vx{k}", f"ax{k}"
total = t
fc_s = ";".join(fc)
cmd = args + ["-filter_complex", fc_s, "-map", f"[{vl}]", "-map", f"[{al}]", "-c:v", "libx264", "-preset", "veryfast",
              "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(out / "연습.mp4")]
print("총 길이(예상) %.1f초" % total)
subprocess.run(cmd, check=True)
fmt = lambda x: f"{int(x // 60)}:{x % 60:04.1f}"
caps = [f"{fmt(s + 0.8)} {c['bubble']}" for s, c in zip(starts, clips)]
(out / "연습자막.txt").write_text("\r\n".join(caps) + "\r\n", encoding="utf-8", newline="")
pans = [f"{fmt(s + 0.2)}-{fmt(s + c['dur'] - 0.2)} 악보패널/패널_{k:02d}.png" for k, (s, c) in enumerate(zip(starts, clips), start=1)]
(out / "연습악보.txt").write_text("\r\n".join(pans) + "\r\n", encoding="utf-8", newline="")
print("자막/악보 시간 작성 완료")
