#!/usr/bin/env python3
"""완성 영상 점검용: 장면마다 한 프레임씩 뽑아 한 장으로 붙인다.

사용법: python3 preview.py <영상.mp4> <출력.png> [장 수=10]
첫 장은 0.1초(첫 화면 = 이탈을 막는 화면), 나머지는 고르게 나눈 시점.
"""
import subprocess, sys, os, tempfile

video, out = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 10
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", video], capture_output=True, text=True).stdout)
times = [0.1] + [dur * (i + 0.5) / (n - 1) for i in range(n - 1)]
tmp = tempfile.mkdtemp()
files = []
for i, t in enumerate(times):
    f = os.path.join(tmp, f"{i}.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", video,
                    "-frames:v", "1", "-vf", "scale=216:-1", f])
    files.append(f)
half = (len(files) + 1) // 2
args = sum([["-i", f] for f in files], [])
top = "".join(f"[{i}]" for i in range(half)) + f"hstack={half}[a]"
bot = "".join(f"[{i}]" for i in range(half, len(files))) + \
      f"hstack={len(files) - half},pad={216 * half}:ih[b]"
subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex",
                f"{top};{bot};[a][b]vstack", out])
print(out)
