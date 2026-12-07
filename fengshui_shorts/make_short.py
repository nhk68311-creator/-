#!/usr/bin/env python3
"""풍수지리 쇼츠 자동 제작기.

episode.json 하나로 다음을 자동 처리한다.
  1) 무료 스톡 영상(Mixkit) / 배경음악 다운로드 (캐시)
  2) ElevenLabs 나레이션 + 글자 단위 타임스탬프 생성 (캐시)
  3) 문장 사이 긴 쉼 압축
  4) 1080x1920 세로 영상 편집 (문장마다 장면 전환, 자막, 상단 타이틀, BGM 덕킹)

사용법:  python3 make_short.py episodes/01_현관풍수/episode.json
"""
import base64, json, os, re, subprocess, sys, urllib.request

W, H, FPS = 1080, 1920, 30
UA = {"User-Agent": "Mozilla/5.0"}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"명령 실패: {' '.join(cmd)}\n{r.stderr[-2000:]}")
    return r


def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "csv=p=0", path]).stdout)


def fetch(url, path):
    if os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        data = r.read()
    open(path, "wb").write(data)


def mixkit_clip(cid, cache):
    path = f"{cache}/mixkit_{cid}.mp4"
    for res in (1080, 720):
        try:
            fetch(f"https://assets.mixkit.co/videos/{cid}/{cid}-{res}.mp4", path)
            return path
        except Exception:
            pass
    sys.exit(f"Mixkit 영상 {cid} 다운로드 실패")


def tts(ep, out_dir):
    mp3, aj = f"{out_dir}/voice_raw.mp3", f"{out_dir}/align.json"
    if os.path.exists(mp3) and os.path.exists(aj):
        return mp3, json.load(open(aj))
    text = " ".join(l["text"] for l in ep["lines"])
    body = {"text": text, "model_id": ep.get("model_id", "eleven_multilingual_v2"),
            "language_code": "ko"}
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{ep['voice_id']}/with-timestamps"
        "?output_format=mp3_44100_128",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 # 클라우드 환경에선 프록시가 실제 키로 바꿔 넣는다. 로컬에선 환경변수 사용.
                 "xi-api-key": os.environ.get("ELEVENLABS_API_KEY", "proxy")})
    r = json.load(urllib.request.urlopen(req, timeout=180))
    open(mp3, "wb").write(base64.b64decode(r["audio_base64"]))
    json.dump(r["alignment"], open(aj, "w"), ensure_ascii=False)
    return mp3, r["alignment"]


def sentence_spans(ep, align):
    """각 문장의 (시작, 끝) 시간을 원본 음성 기준으로 구한다."""
    chars, st, en = (align["characters"], align["character_start_times_seconds"],
                     align["character_end_times_seconds"])
    spans, pos = [], 0
    for line in ep["lines"]:
        n = len(line["text"])
        idx = [i for i in range(pos, pos + n) if chars[i].strip()]
        spans.append((st[idx[0]], en[idx[-1]]))
        pos += n + 1  # 문장 사이 공백
    return spans


def tighten(raw, spans, out_dir, gap, speed=1.0):
    """문장별로 잘라 쉼을 gap 초로 맞춰 다시 잇는다. 새 타이밍을 돌려준다."""
    parts, timing, t = [], [], 0.0
    total = duration(raw)
    for i, (s, e) in enumerate(spans):
        s0, e0 = max(0, s - 0.05), min(total, e + 0.12)
        p = f"{out_dir}/seg_{i:02d}.wav"
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{s0:.3f}", "-to", f"{e0:.3f}", "-i", raw,
             "-af", f"afade=t=in:d=0.02,areverse,afade=t=in:d=0.04,areverse,atempo={speed}",
             "-ar", "44100", "-ac", "1", p])
        d = duration(p)
        timing.append((t, t + d))
        parts.append(p)
        t += d + gap
    lst = f"{out_dir}/segs.txt"
    sil = f"{out_dir}/gap.wav"
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"anullsrc=r=44100:cl=mono", "-t", f"{gap}", sil])
    with open(lst, "w") as f:
        for p in parts:
            f.write(f"file '{os.path.abspath(p)}'\nfile '{os.path.abspath(sil)}'\n")
    voice = f"{out_dir}/voice.wav"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, voice])
    return voice, timing


def ass_time(t):
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def wrap(text, width=12):
    """한 줄 최대 width 글자 정도로 어절 단위 줄바꿈."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur); cur = w
        else:
            cur = f"{cur} {w}".strip()
    lines.append(cur)
    return r"\N".join(lines)


def make_ass(ep, timing, end, path):
    hl = "{\\c&H00E1FF&}"  # 노란색 (BGR)
    events = []
    for line, (s, e) in zip(ep["lines"], timing):
        txt = wrap(line["text"])
        for k in line.get("highlight", []):
            for w in k.split():  # 줄바꿈돼도 색이 유지되도록 어절 단위로
                txt = txt.replace(w, hl + w + "{\\c&HFFFFFF&}", 1)
        pop = "{\\fscx80\\fscy80\\t(0,120,\\fscx100\\fscy100)}"
        events.append(f"Dialogue: 0,{ass_time(s)},{ass_time(e + 0.25)},Sub,,0,0,0,,{pop}{txt}")
    title = ep["title"].replace("\n", r"\N")
    events.append(f"Dialogue: 1,{ass_time(0)},{ass_time(end)},Title,,0,0,0,,{title}")
    if ep.get("channel"):
        events.append(f"Dialogue: 1,{ass_time(0)},{ass_time(end)},Tag,,0,0,0,,{ep['channel']}")
    open(path, "w", encoding="utf-8").write(f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Noto Sans KR Black,88,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,7,3,2,70,70,560,1
Style: Title,Black Han Sans,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,3,26,0,8,60,60,190,1
Style: Tag,Noto Sans KR Black,54,&H00B4E6FF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,4,0,8,60,60,465,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(events) + "\n")


def render(ep, ep_dir, cache, fonts):
    out_dir = f"{ep_dir}/build"
    os.makedirs(out_dir, exist_ok=True)
    raw, align = tts(ep, out_dir)
    voice, timing = tighten(raw, sentence_spans(ep, align), out_dir,
                            ep.get("gap", 0.22), ep.get("voice_speed", 1.0))
    end = timing[-1][1] + 0.9
    # 장면 길이: 다음 문장 시작까지
    starts = [s for s, _ in timing] + [end]
    starts[0] = 0.0
    inputs, filters = [], []
    for i, line in enumerate(ep["lines"]):
        d = starts[i + 1] - starts[i]
        clip = mixkit_clip(line["clip"], cache)
        ss = line.get("start", 0.5)
        inputs += ["-stream_loop", "-1", "-ss", str(ss), "-t", f"{d:.3f}", "-i", clip]
        # 세로로 꽉 차게 크롭 + 천천히 확대(켄번스)
        filters.append(
            f"[{i}:v]scale={W*1.12:.0f}:{H*1.12:.0f}:force_original_aspect_ratio=increase,"
            f"crop={W*1.12:.0f}:{H*1.12:.0f},fps={FPS},"
            # 천천히 흐르는 패닝(장면마다 방향 교대)
            f"crop={W}:{H}:x='(iw-ow)*{'t' if i % 2 else '(1-t'}/{d:.3f}{'' if i % 2 else ')'}':y='(ih-oh)/2',"
            f"setsar=1,eq=brightness=-0.04:saturation=1.08,"
            f"trim=duration={d:.3f},setpts=PTS-STARTPTS[v{i}]")
    n = len(ep["lines"])
    ass = f"{out_dir}/subs.ass"
    make_ass(ep, timing, end, ass)
    # 상단 그라데이션 띠 + 자막
    filters.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cat]")
    filters.append(f"[cat]drawbox=x=0:y=0:w={W}:h=540:color=black@0.35:t=fill,"
                   f"subtitles={ass}:fontsdir={fonts}[vout]")
    vi = n
    bgm = f"{cache}/bgm_{os.path.basename(ep['bgm'])}"
    fetch(ep["bgm"], bgm)
    inputs += ["-i", voice, "-stream_loop", "-1", "-i", bgm]
    filters.append(f"[{vi+1}:a]volume={ep.get('bgm_volume', 0.12)},atrim=0:{end:.3f},"
                   f"afade=t=out:st={end-1.2:.3f}:d=1.2[bg]")
    filters.append(f"[{vi}:a]apad=whole_dur={end:.3f},volume=1.6,asplit[vo][vk]")
    filters.append("[bg][vk]sidechaincompress=threshold=0.05:ratio=6:release=400[bgd]")
    filters.append("[bgd][vo]amix=inputs=2:duration=longest:normalize=0,"
                   "loudnorm=I=-14:TP=-1.5[aout]")
    out = f"{ep_dir}/{ep['output']}"
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters),
         "-map", "[vout]", "-map", "[aout]", "-t", f"{end:.3f}",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    print(f"완성: {out}  ({end:.1f}초)")
    return out


if __name__ == "__main__":
    ep_path = sys.argv[1]
    here = os.path.dirname(os.path.abspath(__file__))
    ep = json.load(open(ep_path, encoding="utf-8"))
    render(ep, os.path.dirname(os.path.abspath(ep_path)), f"{here}/.cache", f"{here}/fonts")
