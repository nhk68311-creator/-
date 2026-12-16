#!/usr/bin/env python3
"""웃긴 사연 쇼츠 자동 제작기 (사이다 스토리 make_funny.py 를 바탕으로, 공통 엔진 shorts_core 사용).

episode.json 하나로 다음을 자동 처리한다.
  1) 줄마다 목소리가 다른 ElevenLabs 나레이션(줄 단위 생성·캐시: 고친 줄만 크레딧 소모)
  2) 음성 인식(STT)으로 실제 말한 시간에 자막 보정, 문장 경계는 실제 조용한 지점에서 절단
  3) 1080x1920 편집: 어둡게 깐 분위기 영상 + 메신저 말풍선/메일 카드 + 단어 팝업 자막 + 효과음 + BGM

사용법:  python3 make_funny.py <작업폴더>/episodes/01_제목/episode.json
  작업폴더(episodes 의 상위 폴더)에 .cache/ 와 credits_log.json 이 생긴다. 환경변수 SHORTS_WORK 로 바꿀 수 있다.
"""
import base64, hashlib, json, os, re, subprocess, sys, time, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # python3 -I 로 돌려도 옆의 shorts_core.py 를 찾게
from shorts_core import *   # noqa: F401,F403  채널 공통 엔진(원본: 저장소 shorts_core/core.py)


# 채널 고정 설정 ─ 에피소드마다 바꾸지 않는다. (풍수 채널의 Jisoo iWLjl1zCuqXRkW6494ve 와는 다른 목소리)
VOICES = {   # 인물 → ElevenLabs voice_id. 줄의 "voice" 에 인물 키를 적는다(기본 narr). 한 줄에는 한 사람만.
    "narr": "iWLjl1zCuqXRkW6494ve",   # Jisoo — 나레이션 + 주인공 '나'(사용자가 메인 목소리로 지정)
    "me": "iWLjl1zCuqXRkW6494ve",     # 주인공 '나'의 대사(나레이션과 같은 Jisoo, 자막 색만 다름)
    "boss": "WljUh3o3vLXypXEdZo4j",   # Jaeyoon — 30대 중반 남성(팀장·상사 역)
    "ceo": "wzMVIc8FAFmgMxFpN0uM",    # Deok pal — 굵고 거친 중년 남성(대표·어른 역)
}
VOICE_MODEL = "eleven_v3"
DEFAULT_BGM = "file:브금대통령_BlackComedy.mp3"   # 브금대통령 Black Comedy (funny_story/music/ 에 있는 파일)
FALLBACK_BGM = "https://assets.mixkit.co/music/188/188.mp3"   # 파일이 없을 때: Mixkit 'Echoes' (출처 표기 불필요)
CLOSING = ""      # 웃긴 사연은 말로 하는 마무리 멘트 없이 펀치라인으로 끝낸다(구독 유도는 업로드 글에서)
MAX_CHARS_PER_VIDEO = 450     # 약 60초 안전선
MAX_SECONDS = 60
SPEAKER_COLOR = {"narr": r"{\c&HFFFFFF&}", "me": r"{\c&HB4FFB4&}", "boss": r"{\c&H8080FF&}", "ceo": r"{\c&HFFC878&}"}   # 흰색 / 연한 빨강(팀장) / 연한 파랑(대표)


def add_bgm(video, ep, cache, end, out):
    """마지막 단계: 배경음악을 곡 처음부터 '그대로' 깐다.
    자르거나 이어 붙이지 않고, 말할 때 줄이지도(덕킹) 않고, 음량도 실시간으로 바꾸지 않는다.
    곡 전체 음량을 한 번 재서 고정 이득만 준다. 영상이 끝나는 마지막 1.5초만 부드럽게 줄인다."""
    url = ep.get("bgm", DEFAULT_BGM)
    if url.startswith("file:"):      # 작업 폴더의 music/ 에 둔 파일(예: file:브금대통령_BlackComedy.mp3)
        bgm = os.path.join(os.path.dirname(os.path.abspath(cache)), "music", url[5:])
        if not os.path.exists(bgm):
            print(f"⚠ BGM 파일이 없어 기본곡으로 대신합니다: {bgm}")
            url = FALLBACK_BGM
            bgm = fetch(url, f"{cache}/bgm_{os.path.basename(url)}")
    else:
        bgm = fetch(url, f"{cache}/bgm_{os.path.basename(url)}")
    gain = ep.get("bgm_lufs", -24) - lufs(bgm)        # 나레이션(-16)보다 약 8dB 아래
    loop = ["-stream_loop", "-1"] if duration(bgm) < end else []   # 곡이 영상보다 짧을 때만 반복
    fade_in = ep.get("bgm_fadein", 0)       # 초: 작게 시작해 이 시간 동안 점점 커진다
    ramp = ""
    if fade_in:
        st = ep.get("bgm_start", 0.12)       # 시작 음량(1.0 = 최종 음량)
        ramp = f"volume='{st}+(1-{st})*min(t/{fade_in},1)':eval=frame,"
    intro_db = 0 if fade_in else ep.get("bgm_intro_db", 0)   # 시작 구간은 더 크게 들리게(기본 +6dB)
    if intro_db:
        sec, B = ep.get("bgm_intro_sec", 4), 10 ** (intro_db / 20)
        # 처음 sec초는 +intro_db, 그 뒤 1초에 걸쳐 부드럽게 원래 음량으로(잘라 붙이지 않고 곡은 그대로)
        ramp = (f"volume='if(lt(t,{sec}),{B:.4f},if(lt(t,{sec + 1}),{B:.4f}+(1-{B:.4f})*(t-{sec}),1))':eval=frame,")
    fc = (f"[1:a]aresample=44100,volume={gain:.2f}dB,{ramp}atrim=0:{end:.3f},"
          f"afade=t=out:st={max(0, end - 1.5):.3f}:d=1.5[bg];"
          f"[0:a][bg]amix=inputs=2:duration=first:normalize=0,"
          f"alimiter=limit=0.89:level=false[a]")
    run(["ffmpeg", "-y", "-v", "error", "-i", video, *loop, "-i", bgm,
         "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-movflags", "+faststart",
         "-t", f"{end:.3f}", out])


# ───────────────────────── 나레이션 (줄마다 목소리) ─────────────────────────

def voice_of(line):
    return VOICES[line.get("voice", "narr")]


def tts_lines(ep, out_dir, log_path):
    """줄마다 따로 만들어 캐시한다. 글자·목소리가 그대로인 줄은 다시 만들지 않는다(크레딧 0).
    eleven_v3 가 말끝을 뚝 자르는 일이 있어 모든 줄 끝에 ' ...' 를 붙여 보낸다(자막 계산은 무시)."""
    total = sum(len(l["text"]) for l in ep["lines"])
    limit = ep.get("max_chars", MAX_CHARS_PER_VIDEO)
    if total > limit:
        sys.exit(f"대본이 {total}자입니다. 1편당 {limit}자 이하로 줄여 주세요.")
    model, tail = ep.get("voice_model", VOICE_MODEL), ep.get("tts_tail", " ...")
    res = []
    for i, line in enumerate(ep["lines"]):
        key = json.dumps([voice_of(line), model, ep.get("voice_settings"), tail, line["text"]], ensure_ascii=False)
        h = hashlib.sha1(key.encode()).hexdigest()[:10]
        mp3, aj, kf = (f"{out_dir}/v_{h}.{x}" for x in ("mp3", "json", "key"))
        if not (os.path.exists(mp3) and os.path.exists(aj) and os.path.exists(kf) and open(kf).read() == key):
            text = line["text"] + tail
            log, month = spend(len(text), log_path)
            body = {"text": text, "model_id": model, "language_code": "ko"}
            if ep.get("voice_settings"):
                body["voice_settings"] = ep["voice_settings"]
            req = urllib.request.Request(
                f"https://api.elevenlabs.io/v1/text-to-speech/{voice_of(line)}/with-timestamps"
                "?output_format=mp3_44100_128", data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json",
                         "xi-api-key": os.environ.get("ELEVENLABS_API_KEY", "proxy")})   # 클라우드에선 프록시가 키를 넣는다
            resp = urllib.request.urlopen(req, timeout=180)
            cost = int(resp.headers.get("character-cost") or len(text))
            r = json.load(resp)
            open(mp3, "wb").write(base64.b64decode(r["audio_base64"]))
            json.dump(r["alignment"], open(aj, "w"), ensure_ascii=False)
            open(kf, "w").write(key)
            log[month]["credits"] += cost
            log[month]["videos"] += 1 if i == 0 else 0
            json.dump(log, open(log_path, "w"), ensure_ascii=False, indent=2)
            print(f"  줄 {i:02d} 나레이션: {cost} 크레딧 (이번 달 전 채널 {log[month]['credits'] + account_credits(log_path, month)}/{MONTHLY_BUDGET})")
        res.append((mp3, json.load(open(aj))))
    return res


def line_words(text, align):
    st, en = align["character_start_times_seconds"], align["character_end_times_seconds"]
    return [[m.group(), st[m.start()], en[m.end() - 1]] for m in re.finditer(r"\S+", text)]


def stt_line(mp3, out_dir):
    """줄 하나를 음성 인식에 돌려 실제로 말한 단어 시간을 얻는다(캐시)."""
    cache = mp3[:-4] + ".stt"
    key = open(mp3[:-4] + ".key").read()
    if os.path.exists(cache) and json.load(open(cache)).get("key") == key:
        return json.load(open(cache))["words"]
    boundary = "----cs" + str(int(time.time() * 1000))
    parts = []
    for k, v in [("model_id", "scribe_v1"), ("language_code", "kor"), ("timestamps_granularity", "word")]:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append((f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="v.mp3"\r\n'
                  f'Content-Type: audio/mpeg\r\n\r\n').encode() + open(mp3, "rb").read() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/speech-to-text", data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                 "xi-api-key": os.environ.get("ELEVENLABS_API_KEY", "proxy")})
    r = json.load(urllib.request.urlopen(req, timeout=180))
    ws = [(w["text"], w["start"], w["end"]) for w in r.get("words", []) if w.get("type") == "word"]
    json.dump({"key": key, "words": ws}, open(cache, "w"), ensure_ascii=False)
    return ws


def tighten_lines(ep, raws, words, out_dir, gap, speed):
    """줄마다 실제로 조용한 지점에서 잘라 목소리별 음량을 -16 LUFS 로 맞추고, 쉼을 gap 초로 맞춰 잇는다.
    줄에 "pause" 가 있으면 그 줄 뒤 쉼을 그 값(초)으로 쓴다(반전 앞 정적 등)."""
    parts, timing, new_words, t = [], [], [], 0.0
    sil_cache = {}
    for i, (mp3, ws) in enumerate(zip(raws, words)):
        total = duration(mp3)
        cuts = cut_points([(ws[0][1], ws[-1][2])], silences(mp3), energy_env(mp3), total)
        s0, e0 = cuts[0]
        p, q = f"{out_dir}/seg_{i:02d}.wav", f"{out_dir}/seg_{i:02d}n.wav"
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{s0:.3f}", "-to", f"{e0:.3f}", "-i", mp3,
             "-af", f"afade=t=in:d=0.008,areverse,afade=t=in:d=0.04,areverse,atempo={speed}",
             "-ar", "44100", "-ac", "1", p])
        g = max(-8.0, min(8.0, -16 - lufs(p)))      # 목소리마다 다른 음량을 맞춘다(과한 보정은 제한)
        run(["ffmpeg", "-y", "-v", "error", "-i", p, "-af", f"volume={g:.2f}dB", q])
        d = duration(q)
        new_words.append([(w, t + (a - s0) / speed, t + (b - s0) / speed) for w, a, b in ws])
        timing.append((t, t + d))
        gp = ep["lines"][i].get("pause", gap)
        if gp not in sil_cache:
            sil_cache[gp] = f"{out_dir}/gap_{int(gp * 1000)}.wav"
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                 "-t", f"{gp}", sil_cache[gp]])
        parts.append((q, sil_cache[gp]))
        t += d + gp
    lst = f"{out_dir}/segs.txt"
    with open(lst, "w") as f:
        for q, sl in parts:
            f.write(f"file '{os.path.abspath(q)}'\nfile '{os.path.abspath(sl)}'\n")
    voice = f"{out_dir}/voice.wav"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, voice])
    return voice, timing, new_words


# ───────────────────────── 메신저 화면 (Pillow) ─────────────────────────

FONT_PATH = None   # render() 가 채운다


def _font(size):
    from PIL import ImageFont
    return ImageFont.truetype(FONT_PATH, size)


def _wrap(text, font, maxw):
    lines, cur = [], ""
    for ch in text:
        if font.getlength(cur + ch) > maxw and cur:
            lines.append(cur.strip()); cur = ch
        else:
            cur += ch
    return lines + ([cur.strip()] if cur.strip() else [])


PANEL_X0, PANEL_X1, PANEL_Y0, PANEL_Y1 = 50, 1030, 470, 1170
BUBBLE_FS, NAME_FS, BUBBLE_MAXW = 52, 34, 700


def render_bubble(b, path):
    """말풍선 하나를 투명 PNG 로 그린다. 반환: 높이(px).
    b = {"who": "other"|"me"|"sys", "name": "...", "text": "...", "title": "(sys 카드 제목)"}"""
    from PIL import Image, ImageDraw
    f, fn = _font(BUBBLE_FS), _font(NAME_FS)
    who = b.get("who", "other")
    b = {k: (v.replace("…", "...").replace("·", "/") if isinstance(v, str) else v) for k, v in b.items()}   # 글꼴에 없는 기호
    if who == "sys":     # 가운데 정렬 안내/메일 카드 (제목 + 본문 여러 줄)
        rows = ([("title", b["title"])] if b.get("title") else []) + [("body", t) for t in b["text"].split("\n")]
        fs_t, fs_b = _font(40), _font(38)
        w = int(max((fs_t if k == "title" else fs_b).getlength(t) for k, t in rows)) + 90
        h = 40 + sum(58 if k == "title" else 52 for k, _ in rows)
        im = Image.new("RGBA", (W, h + 10), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        x0 = (W - w) // 2
        d.rounded_rectangle([x0, 0, x0 + w, h], 30, fill=(250, 250, 252, 235), outline=(255, 212, 0, 255), width=5)
        y = 22
        for k, t in rows:
            ft = fs_t if k == "title" else fs_b
            d.text((W // 2, y), t, font=ft, fill=(20, 20, 30, 255) if k == "title" else (60, 60, 75, 255), anchor="ma")
            y += 58 if k == "title" else 52
        im.save(path)
        return h + 10
    lines = _wrap(b["text"], f, BUBBLE_MAXW)
    tw = int(max(f.getlength(t) for t in lines))
    bw, bh = tw + 64, len(lines) * (BUBBLE_FS + 14) + 36
    name_h = (NAME_FS + 12) if (who == "other" and b.get("name")) else 0
    h = name_h + bh
    im = Image.new("RGBA", (W, h + 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if who == "me":
        x0 = PANEL_X1 - 30 - bw
        fill, txt = (255, 226, 60, 255), (25, 25, 30, 255)
    else:
        x0 = PANEL_X0 + 30
        fill, txt = (255, 255, 255, 255), (25, 25, 30, 255)
        if name_h:
            d.text((x0 + 8, 0), b["name"], font=fn, fill=(235, 235, 240, 255))
    d.rounded_rectangle([x0, name_h, x0 + bw, name_h + bh], 34, fill=fill)
    y = name_h + 18
    for t in lines:
        d.text((x0 + 32, y), t, font=f, fill=txt)
        y += BUBBLE_FS + 14
    im.save(path)
    return h + 10


def render_panel(title, path):
    """메신저 창 배경(반투명 어두운 판 + 위쪽 방 이름 줄)."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([PANEL_X0, PANEL_Y0, PANEL_X1, PANEL_Y1], 44, fill=(16, 20, 32, 150))
    d.rounded_rectangle([PANEL_X0, PANEL_Y0, PANEL_X1, PANEL_Y0 + 84], 44, fill=(16, 20, 32, 215))
    d.rectangle([PANEL_X0, PANEL_Y0 + 50, PANEL_X1, PANEL_Y0 + 84], fill=(16, 20, 32, 215))
    d.text((W // 2, PANEL_Y0 + 42), title, font=_font(40), fill=(255, 255, 255, 255), anchor="mm")
    im.save(path)


# ───────────────────────── 자막 ─────────────────────────

def make_ass(ep, timing, words, end, path):
    YEL, WHT = r"{\c&H00E5FF&}", r"{\c&HFFFFFF&}"
    ev = []
    for li, (line, ws) in enumerate(zip(ep["lines"], words)):
        WHT = SPEAKER_COLOR.get(line.get("voice", "narr"), r"{\c&HFFFFFF&}")   # 인물마다 자막 기본색이 다르다
        keys = {k for h in line.get("highlight", []) for k in h.split()}
        rep = line.get("sub_replace", {})   # 자막에만 보이는 글자 바꾸기(예: {"일이,": "1이,"}). 음성은 그대로라 크레딧 0
        ws = [(rep.get(w, w), a, b) for w, a, b in ws]
        cs = chunks(ws)
        for ci, c in enumerate(cs):
            s = c[0][1] - 0.05
            e = cs[ci + 1][0][1] - 0.05 if ci + 1 < len(cs) else timing[li][1] + 0.15
            txt = " ".join((YEL + w + WHT) if (w in keys or w.rstrip(".,!?…") in keys) else w for w, _, _ in c)
            pop = r"{\fscx72\fscy72\t(0,90,\fscx112\fscy112)\t(90,170,\fscx100\fscy100)}"
            ev.append(f"Dialogue: 2,{ass_time(s)},{ass_time(e)},Word,,0,0,0,,{{\\pos(540,1260)}}{pop}{txt}")
    if ep.get("hook_title"):
        ev += title_events(ep["hook_title"], end)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Word,Black Han Sans,132,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,10,5,5,60,60,0,1
Style: TitleTop,Jalnan Gothic,78,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,8,6,8,40,40,0,1
Style: TitleMain,Jalnan Gothic,124,&H0000E5FF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,11,8,8,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    open(path, "w", encoding="utf-8").write(head + "\n".join(ev) + "\n")


# ───────────────────────── 영상 ─────────────────────────

def shot_filter(i, d, mode, line, first, t0=0.0):
    """세로 크롭 → 컷 시작 줌 펀치(1.22→1.0) 후 아주 천천히 줌인 → 어둡게 → 흰 플래시(풍수 채널과 같은 컷 호흡).
    첫 컷은 line 의 zoomin(첫 효과음에 맞춰 0.3초 만에 확 줌인)·shake(흔들림)를 쓴다."""
    dim = {"chat": "brightness=-0.30:contrast=1.05:saturation=0.9", "mood": "brightness=-0.12:contrast=1.08:saturation=1.1",
           "bright": "brightness=-0.03:contrast=1.05:saturation=1.1"}.get(mode, "brightness=-0.12")
    zoom = "if(lt(on,7),1.22-0.22*on/7,1+0.0016*(on-7))" if line.get("punch", True) else "1+0.0012*on"
    if first and line.get("zoomin"):
        n = int(FPS * 0.3)
        zoom = f"1+0.0012*on+0.24*sin(PI/2*min(on/{n},1))"
    f = (f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},setsar=1,"
         f"zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={W}x{H}:fps={FPS},"
         + ("gblur=sigma=7," if mode == "chat" else "") + f"eq={dim}")
    if line.get("shake"):      # shake: true = 이 줄 내내, 숫자 = 영상 처음 N초 동안만
        sec = line["shake"] if isinstance(line["shake"], (int, float)) and not isinstance(line["shake"], bool) else 1e9
        if t0 < sec:
            on = f"lt(t+{t0:.3f},{sec})"
            f += (f",pad={W+40}:{H+40}:20:20,"
                  f"crop={W}:{H}:x='20+12*if({on},sin(t*53),0)':y='20+12*if({on},cos(t*47),0)'")
    if not first:
        f += ",fade=t=in:st=0:d=0.10:color=white"
    return f + f",trim=duration={d:.3f},setpts=PTS-STARTPTS[v{i}]"


def render(ep, ep_dir, cache, fonts):
    global FONT_PATH
    FONT_PATH = os.path.join(fonts, "BlackHanSans.ttf")   # 말풍선 글꼴(잘난체는 공백 글자가 없어 Pillow 에서 네모로 나온다)
    out_dir = f"{ep_dir}/build"
    os.makedirs(out_dir, exist_ok=True)
    raws = tts_lines(ep, out_dir, os.path.join(os.path.dirname(cache), "credits_log.json"))
    words = []
    for i, (line, (mp3, al)) in enumerate(zip(ep["lines"], raws)):
        ws = [list(w) for w in [line_words(line["text"], al)]][0]
        try:
            ws = refine_with_stt([[tuple(w) for w in ws]], stt_line(mp3, out_dir))[0]
            ws = [list(w) for w in ws]
        except Exception as e:
            print(f"경고: 줄 {i} 음성 인식 보정 실패, TTS 타이밍 사용:", e)
        words.append(ws)
    voice, timing, words = tighten_lines(ep, [m for m, _ in raws], words, out_dir,
                                         ep.get("gap", 0.14), ep.get("voice_speed", 1.08))
    pad = ep.get("intro_pad", 0.1)
    if pad:
        timing = [(a + pad, b + pad) for a, b in timing]
        words = [[(w, a + pad, b + pad) for (w, a, b) in ln] for ln in words]
    end = timing[-1][1] + 0.8
    starts = [s for s, _ in timing] + [end]
    starts[0] = 0.0

    # 줄마다 영상 컷 하나(clip 이 목록이면 그 줄을 같은 길이로 나눠 빠르게 교체). 컷 사이마다 흰 플래시 + 줌 펀치.
    shots = []   # (clip, 길이, 모드, 첫 컷?, 줄 번호)
    for li, line in enumerate(ep["lines"]):
        clips = line["clip"] if isinstance(line["clip"], list) else [line["clip"]]
        mode = "chat" if line.get("chat_group") is not None else line.get("mode", "mood")
        seg = (starts[li + 1] - starts[li]) / len(clips)
        for ci, c in enumerate(clips):
            shots.append((c, seg, mode, li == 0 and ci == 0, li))
    n = len(shots)
    inputs, filters, t_acc = [], [], 0.0
    for i, (c, d, mode, first, li) in enumerate(shots):
        cid, cstart = (c.split("@", 1) if isinstance(c, str) and "@" in c else (c, None))
        src = source(cid, cache, ep_dir)
        inputs += ["-stream_loop", "-1", "-ss", str(float(cstart) if cstart else 0.3), "-t", f"{d + 0.1:.3f}", "-i", src]
        filters.append(shot_filter(i, d, mode, ep["lines"][li], first, t_acc))
        t_acc += d
    filters.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cat]")
    cur = "cat"
    ni = n   # 다음 입력 번호

    # 메신저 판 + 말풍선: chat_group 이 같은 줄들 동안 판이 떠 있고, 말풍선은 줄이 시작될 때 아래에서 떠오른다.
    # (영상 컷이 바뀌어도 판과 말풍선은 그대로 이어진다)
    for gi, g in enumerate(ep.get("chat_groups", [])):
        idx = [li for li, l in enumerate(ep["lines"]) if l.get("chat_group") == gi]
        if not idx:
            continue
        t0, t1 = starts[idx[0]], starts[idx[-1] + 1]
        pp = f"{out_dir}/panel_{gi}.png"
        render_panel(g["title"], pp)
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{t1 - t0 + 0.2:.3f}", "-i", pp]
        filters.append(f"[{ni}:v]format=rgba,fade=t=in:st=0:d=0.2:alpha=1,setpts=PTS+{t0:.3f}/TB[p{ni}]")
        filters.append(f"[{cur}][p{ni}]overlay=0:0:eval=init:enable='between(t,{t0:.3f},{t1:.3f})'[o{ni}]")
        cur = f"o{ni}"; ni += 1
        items = [(starts[li] + b.get("delay", 0.0), b) for li in idx for b in ep["lines"][li].get("chat", [])]
        y = PANEL_Y0 + 110
        placed = []
        for bi, (tb, b) in enumerate(items):
            bp = f"{out_dir}/bubble_{gi}_{bi}.png"
            h = render_bubble(b, bp)
            placed.append((tb, bp, y)); y += h + 14
        if y > PANEL_Y1 - 10:
            print(f"⚠ 대화창 {gi} 말풍선이 판 아래로 {y - PANEL_Y1}px 넘칩니다. 말풍선을 줄이거나 chat_group 을 나누세요.")
        for tb, bp, by in placed:
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{t1 - tb + 0.2:.3f}", "-i", bp]
            filters.append(f"[{ni}:v]format=rgba,fade=t=in:st=0:d=0.14:alpha=1,setpts=PTS+{tb:.3f}/TB[b{ni}]")
            filters.append(f"[{cur}][b{ni}]overlay=x=0:y='{by}+34*max(0,1-(t-{tb:.3f})/0.2)':eval=frame:"
                           f"enable='between(t,{tb:.3f},{t1:.3f})'[o{ni}]")
            cur = f"o{ni}"; ni += 1

    ass = f"{out_dir}/subs.ass"
    make_ass(ep, timing, words, end, ass)
    inputs += ["-f", "lavfi", "-i", f"color=c=0xFFE500:s={W}x14:r={FPS}:d={end:.3f}"]
    filters.append(f"[{cur}][{ni}:v]overlay=x='-w+w*t/{end:.3f}':y={H-14}:shortest=1,"
                   f"subtitles={ass}:fontsdir={fonts}[vout]")
    ni += 1
    # 오디오: 나레이션 + 효과음 (배경음악은 마지막 단계에서)
    inputs += ["-i", voice]
    vgain = -16 - lufs(voice)
    filters.append(f"[{ni}:a]adelay={int(pad * 1000)}|{int(pad * 1000)},apad=whole_dur={end:.3f},volume={vgain:.2f}dB[vo]")
    mix, k = ["[vo]"], ni + 1
    vol = {"whoosh": 0.5, "pop": 0.55, "bell": 0.45, "coin": 0.6, "doong": 0.95, "dung": 0.85}
    t = 0.0
    for i, (c, d, mode, first, li) in enumerate(shots):   # 같은 줄 안의 몽타주 컷마다 짧은 휙 소리
        if i and li == shots[i - 1][4]:
            inputs += ["-i", sfx("whoosh", cache)]
            dl = max(0, int((t - 0.2) * 1000))
            filters.append(f"[{k}:a]volume=0.3,adelay={dl}|{dl}[s{k}]")
            mix.append(f"[s{k}]"); k += 1
        t += d
    for i, line in enumerate(ep["lines"]):
        default = ["pop"] if line.get("chat") else (["whoosh"] if 0 < i <= ep.get("fast_cuts_until", 6) else [])
        for name in line.get("sfx", default):
            inputs += ["-i", sfx(name, cache)]
            delay = max(0, int((starts[i] - (0.25 if name == "whoosh" else 0) if i else pad) * 1000))
            filters.append(f"[{k}:a]volume={vol.get(name, 1.0)},adelay={delay}|{delay}[s{k}]")
            mix.append(f"[s{k}]"); k += 1
    filters.append("".join(mix) + f"amix=inputs={len(mix)}:duration=first:normalize=0[aout]")
    nobgm = f"{out_dir}/no_bgm.mp4"
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(filters),
         "-map", "[vout]", "-map", "[aout]", "-t", f"{end:.3f}",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "pcm_s16le", "-ar", "44100", "-f", "matroska", nobgm])
    out = f"{ep_dir}/{ep['output']}"
    add_bgm(nobgm, ep, cache, end, out)
    print(f"완성: {out}  ({end:.1f}초)")
    if end >= MAX_SECONDS:
        print(f"⚠ 길이가 {end:.1f}초로 60초 이상입니다. 쇼츠는 60초 미만이어야 하니 대본을 줄이세요.")
    json.dump({"timing": timing, "starts": starts}, open(f"{out_dir}/timing.json", "w"))
    return out


if __name__ == "__main__":
    ep_path = os.path.abspath(sys.argv[1])
    here = os.path.dirname(os.path.abspath(__file__))
    ep_dir = os.path.dirname(ep_path)
    work = os.environ.get("SHORTS_WORK") or os.path.dirname(os.path.dirname(ep_dir))
    ep = json.load(open(ep_path, encoding="utf-8"))
    render(ep, ep_dir, f"{work}/.cache", os.path.join(os.path.dirname(here), "fonts"))
