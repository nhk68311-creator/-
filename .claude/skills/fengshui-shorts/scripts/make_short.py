#!/usr/bin/env python3
"""풍수지리 쇼츠 자동 제작기 (v2: 다이나믹 편집).

episode.json 하나로 다음을 자동 처리한다.
  1) 영상 소스: Mixkit 무료 스톡 영상 또는 AI 생성 영상 파일
  2) ElevenLabs 나레이션 + 글자 단위 타임스탬프 (캐시)
  3) 문장 사이 쉼 압축
  4) 1080x1920 편집: 컷마다 줌 펀치 + 플래시 전환, 단어 단위 팝업 자막,
     번호 배지(01/02/03), 효과음, 진행 바, BGM 자동 덕킹

사용법:  python3 make_short.py <작업폴더>/episodes/01_현관풍수/episode.json
  작업폴더(episodes 의 상위 폴더)에 .cache/ 와 credits_log.json 이 생긴다.
  다른 위치를 쓰려면 환경변수 SHORTS_WORK 로 지정.
"""
import shutil, base64, json, os, re, subprocess, sys, time, urllib.parse, urllib.request

W, H, FPS = 1080, 1920, 30
UA = {"User-Agent": "Mozilla/5.0"}

# 채널 고정 설정 ─ 에피소드마다 바꾸지 않는다.
VOICE_ID = "iWLjl1zCuqXRkW6494ve"   # ElevenLabs 'Jisoo' (한국어, SNS용 또렷한 톤)
VOICE_MODEL = "eleven_v3"
DEFAULT_BGM = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Monkeys%20Spinning%20Monkeys.mp3"  # Kevin MacLeod, CC BY 4.0 (설명란 출처 표기 필수)
# 길이 기준: 글자 수 제한은 두지 않고 **영상이 60초 미만**이면 된다(채널 주인 지시). 나레이션은 약 7.7자/초라
# 450자를 넘으면 60초를 넘기기 쉬워 그때만 멈춘다. 크레딧 예산은 하루 2편 x 30일 = 60편/월 x 평균 450자 기준.
VIDEOS_PER_MONTH = 60
MAX_CHARS_PER_VIDEO = 450
MAX_SECONDS = 60
MONTHLY_BUDGET = VIDEOS_PER_MONTH * MAX_CHARS_PER_VIDEO   # 27,000 크레딧(ElevenLabs 플랜 한도 안)
SFX = {  # Mixkit 무료 효과음 ID
    "whoosh": 1491, "pop": 2357, "bell": 600, "coin": 1936,
}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"명령 실패: {' '.join(cmd)[:600]}\n{r.stderr[-2000:]}")
    return r


def duration(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "csv=p=0", path]).stdout)


def fetch(url, path):
    if os.path.exists(path):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
        data = r.read()
    open(path, "wb").write(data)
    return path


_search_cache, _used = {}, set()


def mixkit_search(q, cache):
    """Mixkit 검색 결과의 영상 ID 목록(순서대로)."""
    if q not in _search_cache:
        slug = re.sub(r"\s+", "-", q.strip().lower())
        path = fetch(f"https://mixkit.co/free-stock-video/{slug}/", f"{cache}/search/{slug}.html")
        h = open(path, encoding="utf-8", errors="ignore").read()
        ids = []
        for m in re.finditer(r"assets\.mixkit\.co/videos/(\d+)/\1-", h):
            if m.group(1) not in ids:
                ids.append(m.group(1))
        _search_cache[q] = ids
    return _search_cache[q]


def _pixabay(params):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return None
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": key, **params})
    try:   # 브라우저 UA가 없으면 Cloudflare가 막는다
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            return json.load(r).get("hits", [])
    except Exception as e:
        print(f"Pixabay 요청 실패({params.get('q') or params.get('id')}): {e}")
        return None


def _best(h):
    """가장 큰 화질(보통 4K/1080p)의 파일. 가로 영상도 4K면 세로로 잘라도 선명하다."""
    for k in ("large", "medium", "small"):
        v = h["videos"].get(k) or {}
        if v.get("url"):
            return v
    return {}


def pixabay_search(q, cache):
    """Pixabay 검색 결과 [(px아이디, url)]. 주제 관련도 순서를 지키되,
    상위 5개 안의 세로 영상은 앞으로 당긴다. 'ai generated' 태그는 뺀다."""
    ck = f"px:{q}"
    if ck not in _search_cache:
        hits = _pixabay({"q": q, "per_page": 50, "safesearch": "true"}) or []
        hits = [h for h in hits if "ai generated" not in h.get("tags", "") and _best(h)]
        top, rest = hits[:5], hits[5:]
        top.sort(key=lambda h: _best(h)["height"] <= _best(h)["width"])  # 세로 먼저(안정 정렬)
        _search_cache[ck] = [(f"px{h['id']}", _best(h)["url"]) for h in top + rest]
    return _search_cache[ck]


def pixabay_by_id(pid, cache):
    path = f"{cache}/{pid}.mp4"
    if os.path.exists(path):
        return path
    hits = _pixabay({"id": pid[2:]})
    if not hits:
        sys.exit(f"Pixabay 영상 {pid}를 찾을 수 없음 (PIXABAY_API_KEY 확인)")
    return fetch(_best(hits[0])["url"], path)


REACT_POOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "reaction_pool.json")


def pick_reaction(ep_dir):
    """"react:auto" → 놀란 인물 반응 컷 풀(assets/reaction_pool.json)에서 에피소드마다 하나를 무작위로(폴더 이름으로 고정된 난수라 다시 만들어도 같다)."""
    import random
    pool = json.load(open(REACT_POOL, encoding="utf-8"))["pool"]
    e = random.Random(os.path.basename(ep_dir)).choice(pool)
    print(f"반응 컷: {e['clip']} ({e['note']})")
    return e["clip"]


def source(clip, cache, ep_dir):
    """clip 형식
      12345        Mixkit 영상 ID
      "px12345"    Pixabay 영상 ID
      "q:검색어"    Pixabay(관련도 순, 상위권 세로 우선) → Mixkit 순으로 검색해 안 쓴 첫 영상
      그 밖의 문자열  에피소드 폴더 기준 파일 경로"""
    if isinstance(clip, str) and clip.startswith("q:"):
        q = clip[2:]
        for pid, url in pixabay_search(q, cache):
            if pid not in _used:
                _used.add(pid)
                print(f"  {q} → Pixabay {pid}")
                return fetch(url, f"{cache}/{pid}.mp4")
        ids = [i for i in mixkit_search(q, cache) if i not in _used]
        if not ids:
            sys.exit(f"검색 결과 없음: {clip}")
        print(f"  {q} → Mixkit {ids[0]}")
        clip = ids[0]
    if isinstance(clip, str) and clip.startswith("px"):
        _used.add(clip)
        return pixabay_by_id(clip, cache)
    if isinstance(clip, str) and not clip.isdigit():
        return os.path.join(ep_dir, clip)
    cid = int(clip)
    _used.add(str(cid))
    for res in (1080, 720):
        try:
            return fetch(f"https://assets.mixkit.co/videos/{cid}/{cid}-{res}.mp4",
                         f"{cache}/mixkit_{cid}.mp4")
        except Exception:
            pass
    sys.exit(f"Mixkit 영상 {cid} 다운로드 실패")


def synth_doong(path, single=False):
    """'두둥!' — 낮은 북 두 번(작게 → 크게). single=True 면 '둥' 한 번.
    휴대폰 스피커에서도 들리도록 배음을 섞는다."""
    import wave
    import numpy as np
    sr = 44100
    out = np.zeros(int(sr * 1.5))
    rng = np.random.default_rng(7)
    hits = [(0.0, 105, 44, 1.0, 0.2)] if single else [(0.0, 130, 62, 0.75, 0.13), (0.34, 105, 44, 1.0, 0.26)]
    for t0, f0, f1, amp, tau in hits:
        n = int(sr * 1.1)
        t = np.arange(n) / sr
        ph = 2 * np.pi * (f1 * t + (f0 - f1) * 0.06 * (1 - np.exp(-t / 0.06)))
        body = np.sin(ph) + 0.45 * np.sin(2 * ph) + 0.2 * np.sin(3 * ph)
        click = rng.standard_normal(n) * np.exp(-t / 0.012) * 0.5
        hit = amp * (body * np.exp(-t / tau) + click)
        i = int(t0 * sr)
        out[i:i + n] += hit[:len(out) - i]
    out = np.tanh(out * 1.3)
    out *= 0.92 / np.abs(out).max()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767).astype("<i2").tobytes())


def sfx(name, cache):
    if name.startswith("file:"):      # 사용자가 모아 둔 효과음: fengshui_shorts/sfx/<이름>.mp3
        src = os.path.join(os.path.dirname(os.path.abspath(cache)), "sfx", name[5:])
        path = f"{cache}/sfx/user_{os.path.splitext(name[5:])[0]}.wav"
        if not os.path.exists(path):      # 앞의 무음을 자르고 가장 큰 소리를 -1dBFS 로 맞춘다
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp.wav"
            run(["ffmpeg", "-y", "-v", "error", "-i", src, "-af",
                 "silenceremove=start_periods=1:start_threshold=-45dB", tmp])
            r = subprocess.run(["ffmpeg", "-nostats", "-i", tmp, "-af", "volumedetect", "-f", "null", "-"],
                               capture_output=True, text=True).stderr
            mx = float(re.search(r"max_volume: (-?[\d.]+) dB", r).group(1))
            run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-af", f"volume={-1 - mx:.2f}dB", path])
            os.remove(tmp)
        return path
    if name in ("doong", "dung"):
        path = f"{cache}/sfx/{name}.wav"
        if not os.path.exists(path):
            synth_doong(path, single=(name == "dung"))
        return path
    i = SFX[name]
    return fetch(f"https://assets.mixkit.co/active_storage/sfx/{i}/{i}-preview.mp3",
                 f"{cache}/sfx/{i}.mp3")


# ───────────────────────── 나레이션 ─────────────────────────

def spend(n, log_path):
    """이번 달 사용량을 기록하고 예산을 넘으면 멈춘다."""
    import datetime
    month = datetime.date.today().strftime("%Y-%m")
    log = json.load(open(log_path)) if os.path.exists(log_path) else {}
    m = log.setdefault(month, {"credits": 0, "videos": 0})
    if m["credits"] + n > MONTHLY_BUDGET:
        sys.exit(f"이번 달 나레이션 예산 초과: 사용 {m['credits']} + {n} > {MONTHLY_BUDGET}")
    return log, month


TAG_RE = re.compile(r"\[[^\]]*\]\s?")


def spoken(line):
    """TTS 에 보낼 문장. 줄에 "voice_text" 가 있으면 그것을 쓴다(eleven_v3 오디오 태그 포함 가능:
    예 "[shouts] 잠깐! [urgent] 방 색깔…"). 태그를 뺀 글자는 반드시 text 와 같아야 한다(자막 시간 계산용)."""
    vt = line.get("voice_text")
    if not vt:
        return line["text"]
    if TAG_RE.sub("", vt).strip() != line["text"]:
        sys.exit(f"voice_text 에서 [태그]를 빼면 text 와 같아야 합니다: {line['text']}")
    return vt


SHOUT_WORD = "잠깐! "
SHOUT_ASSET = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "shout", "shout7.mp3")


def shout_on(ep):
    return ep.get("shout_first", True) is not False and ep["lines"][0]["text"].startswith("잠깐!")


def tts_lines(ep):
    """TTS 에 실제로 보내는 줄. 첫 "잠깐!" 은 따로 소리쳐 끼우므로(shout_first) 본문 TTS 에서는 뺀다.
    (eleven_v3 가 "잠깐! 잠깐!" 처럼 두 번 읽는 일이 있어서 2026-12-22 채널 주인 지적 후 이렇게 바꿨다.)"""
    out = spoken_lines(ep)
    if shout_on(ep):
        out[0] = out[0].replace(SHOUT_WORD, "", 1)
    return out


def spoken_lines(ep):
    """줄마다 TTS 에 보낼 문장. 마지막 줄(구독 멘트)은 밝고 활기차게 끝나도록 앞에 오디오 태그를 붙인다
    (기본 "[cheerfully]", 2026-12-17 채널 주인 "마지막이 너무 밋밋해, 밝은 목소리로"). 끄려면 "outro_tag": ""."""
    out = [spoken(l) for l in ep["lines"]]
    tag = ep.get("outro_tag", "[cheerfully]")
    if tag and out and not out[-1].lstrip().startswith("["):
        out[-1] = f"{tag} {out[-1]}"
    return out


OUTRO_ASSET = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "outro", "outro_voice.json")


def load_outro(ep, last_spoken, voice_id, model, tail):
    """확정된 마지막 멘트 음성(assets/outro/outro_voice.mp3, 22편에서 만든 것)을 그대로 쓸 수 있으면 그 정보를 돌려준다.
    2026-12-17 채널 주인: "마지막 나레이션은 매번 새로 만들지 말고 그대로 사용". 마지막 줄 문장·목소리·모델이 같을 때만 쓴다.
    끄려면 "outro_audio": false, 다른 파일을 쓰려면 "outro_audio": "<json 경로>"."""
    opt = ep.get("outro_audio", True)
    if opt is False:
        return None
    path = opt if isinstance(opt, str) else OUTRO_ASSET
    if not os.path.exists(path):
        return None
    d = json.load(open(path))
    if d["spoken"] != last_spoken or d["voice_id"] != voice_id or d["model"] != model or d["tail"] != tail:
        return None
    d["mp3"] = os.path.splitext(path)[0] + ".mp3"
    return d


def _mean_db(path, start=None, dur=None):
    cmd = ["ffmpeg", "-v", "info", "-nostats"] + (["-ss", str(start)] if start is not None else []) + \
          ["-i", path] + (["-t", str(dur)] if dur else []) + ["-af", "volumedetect", "-f", "null", "-"]
    m = re.search(r"mean_volume: (-?[\d.]+) dB", subprocess.run(cmd, capture_output=True, text=True).stderr)
    return float(m.group(1)) if m else None


def _splice_last(out_dir, mp3, aj_head, keep_chars, cut, part_mp3, part_align):
    """mp3 의 cut 초까지(앞 글자 keep_chars 개의 정렬 포함) 남기고, 그 뒤에 part_mp3 를 이어 붙인다.
    이어 붙이는 줄의 평균 음량을 앞부분 마지막 12초에 맞춘다(±6dB, 21편 스레드 방식과 같음)."""
    head = f"{out_dir}/voice_head.wav"
    run(["ffmpeg", "-y", "-v", "error", "-i", mp3, "-t", str(cut), "-af", "areverse,afade=t=in:d=0.02,areverse",
         "-ar", "44100", "-ac", "1", head])
    a, b = _mean_db(head, max(0, cut - 12)), _mean_db(part_mp3)
    gain = max(-6.0, min(6.0, a - b)) if a is not None and b is not None else 0.0
    run(["ffmpeg", "-y", "-v", "error", "-i", head, "-i", part_mp3, "-filter_complex",
         "[0:a]aformat=sample_rates=44100:channel_layouts=mono[a];"
         f"[1:a]aformat=sample_rates=44100:channel_layouts=mono,volume={gain:.2f}dB[b];"
         "[a][b]concat=n=2:v=0:a=1", "-c:a", "libmp3lame", "-b:a", "128k", mp3 + ".new.mp3"])
    os.replace(mp3 + ".new.mp3", mp3)
    al = {k: aj_head[k][:keep_chars] for k in ("characters", "character_start_times_seconds", "character_end_times_seconds")}
    al["characters"] += part_align["characters"]
    al["character_start_times_seconds"] += [t + cut for t in part_align["character_start_times_seconds"]]
    al["character_end_times_seconds"] += [t + cut for t in part_align["character_end_times_seconds"]]
    print(f"마지막 줄 이어 붙임: {cut:.2f}초부터, 음량 {gain:+.1f}dB 보정")
    return al


def _tts_call(ep, text, voice_id, model):
    body = {"text": text, "model_id": model, "language_code": "ko"}
    if ep.get("voice_settings"):
        body["voice_settings"] = ep["voice_settings"]
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps?output_format=mp3_44100_128",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "xi-api-key": os.environ.get("ELEVENLABS_API_KEY", "proxy")})
    resp = urllib.request.urlopen(req, timeout=180)
    cost = int(resp.headers.get("character-cost") or len(text))
    return cost, json.load(resp)


def _retake_last(ep, out_dir, old_lines, new_lines, tail, voice_id, model, mp3, aj, log_path, outro=None):
    """앞 줄은 그대로이고 마지막 줄만 바뀌었으면 그 줄만 새로 만들어(확정 멘트면 저장된 음성, 크레딧 0)
    기존 나레이션 뒤에 이어 붙인다. 자르는 자리 = 기존 마지막 줄 첫 글자 시작과 앞 글자 끝의 가운데."""
    old = json.load(open(aj))
    idx = len(" ".join(old_lines[:-1])) + 1                 # 기존 마지막 줄 첫 글자 위치
    cut = round((old["character_end_times_seconds"][idx - 2] + old["character_start_times_seconds"][idx]) / 2, 3)
    if outro:
        return _splice_last(out_dir, mp3, old, idx, cut, outro["mp3"], outro["alignment"])
    text = new_lines[-1] + tail
    log, month = spend(len(text), log_path)
    cost, r = _tts_call(ep, text, voice_id, model)
    part = f"{out_dir}/voice_last.mp3"
    open(part, "wb").write(base64.b64decode(r["audio_base64"]))
    al = _splice_last(out_dir, mp3, old, idx, cut, part, r["alignment"])
    log[month]["credits"] += cost
    json.dump(log, open(log_path, "w"), ensure_ascii=False, indent=2)
    print(f"마지막 줄만 다시 생성: {cost} 크레딧 (이번 달 {log[month]['credits']}/{MONTHLY_BUDGET})")
    return al


def tts(ep, out_dir, log_path):
    mp3, aj = f"{out_dir}/voice_raw.mp3", f"{out_dir}/align.json"
    lines_sp = spoken_lines(ep)
    text = " ".join(lines_sp)
    voice_id = ep.get("voice_id", VOICE_ID)        # 시험용 덮어쓰기(기본은 채널 고정 목소리)
    model = ep.get("voice_model", VOICE_MODEL)
    # eleven_v3 는 대본 맨 끝 글자를 소리가 끝나기 전에 뚝 끊어 내는 일이 있다("꼭이요!" 의 '요' 잘림, 채널 주인 지적).
    # 끝에 말줄임표를 붙여 보내면 마지막 문장이 끝까지 발음되고 소리가 잦아든다. 자막 계산은 이 꼬리를 무시한다.
    tail = ep.get("tts_tail", " ...")
    key = json.dumps([voice_id, model, ep.get("voice_settings"), tail, lines_sp], ensure_ascii=False)
    kf = f"{out_dir}/voice_key.txt"
    if os.path.exists(mp3) and os.path.exists(kf) and open(kf).read() == key:
        return mp3, json.load(open(aj))   # 대본이 그대로면 다시 만들지 않는다(크레딧 0)
    if os.path.exists(mp3) and os.path.exists(kf) and os.path.exists(aj):
        ok = json.loads(open(kf).read())
        if ok[:4] == [voice_id, model, ep.get("voice_settings"), tail] and len(ok[4]) == len(lines_sp) \
                and ok[4][:-1] == lines_sp[:-1]:
            al = _retake_last(ep, out_dir, ok[4], lines_sp, tail, voice_id, model, mp3, aj, log_path,
                              load_outro(ep, lines_sp[-1], voice_id, model, tail))
            json.dump(al, open(aj, "w"), ensure_ascii=False)
            open(kf, "w").write(key)
            return mp3, al
    limit = ep.get("max_chars", MAX_CHARS_PER_VIDEO)   # 60초 미만을 지키는 안전선(약 450자)
    if len(text) > limit:
        sys.exit(f"대본이 {len(text)}자입니다. 1편당 {limit}자 이하로 줄여 주세요.")
    outro = load_outro(ep, lines_sp[-1], voice_id, model, tail)
    # 확정 마지막 멘트가 있으면 그 줄은 만들지 않고(크레딧 0) 앞 줄만 만든 뒤 저장된 음성을 이어 붙인다
    send = tts_lines(ep)
    text = (" ".join(send[:-1]) if outro else " ".join(send)) + tail
    log, month = spend(len(text), log_path)
    cost, r = _tts_call(ep, text, voice_id, model)
    open(mp3, "wb").write(base64.b64decode(r["audio_base64"]))
    al = r["alignment"]
    if shout_on(ep):                                   # 빠진 "잠깐! " 글자 자리를 정렬에 끼워 둔다(시간은 shout_first 가 채움)
        k = len(TAG_RE.match(lines_sp[0]).group(0)) if TAG_RE.match(lines_sp[0]) else 0
        t = al["character_start_times_seconds"][k]
        for key_, vals in (("characters", list(SHOUT_WORD)), ("character_start_times_seconds", [t] * 4),
                           ("character_end_times_seconds", [t] * 4)):
            al[key_] = al[key_][:k] + vals + al[key_][k:]
        mk = f"{out_dir}/shout_done.txt"
        if os.path.exists(mk):
            os.remove(mk)
    if outro:
        n = len(" ".join(lines_sp[:-1]))                   # 앞 줄 마지막 글자 다음(말줄임 꼬리는 버린다)
        gap = ep.get("outro_gap", 0.3)                       # 앞 줄 끝과 마지막 멘트 사이 쉼(다른 문장 사이와 비슷하게)
        lead = outro["alignment"]["character_start_times_seconds"][len(outro["spoken"]) - len(outro["text"])]
        cut = round(al["character_end_times_seconds"][n - 1] + max(0.05, gap - lead), 3)
        al = _splice_last(out_dir, mp3, al, n, cut, outro["mp3"],
                          {k: [" "] + v if k == "characters" else [0.0] + v for k, v in outro["alignment"].items()})
    json.dump(al, open(aj, "w"), ensure_ascii=False)
    open(kf, "w").write(key)
    log[month]["credits"] += cost
    log[month]["videos"] += 1
    json.dump(log, open(log_path, "w"), ensure_ascii=False, indent=2)
    print(f"나레이션 생성: {cost} 크레딧 (이번 달 {log[month]['credits']}/{MONTHLY_BUDGET}, "
          f"{log[month]['videos']}편)" + (" · 마지막 멘트는 저장된 음성 사용(0 크레딧)" if outro else ""))
    return mp3, al


def _env(path, hop=0.02):
    """소리 크기 윤곽(hop 초 간격 RMS) 과 hop 을 돌려준다."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", "8000", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(float)
    n = int(8000 * hop)
    return [float(np.sqrt((x[i:i + n] ** 2).mean())) for i in range(0, len(x) - n, n)], hop


def shout_first(ep, out_dir, mp3, al, log_path):
    """첫 줄이 "잠깐!"으로 시작하면 확정 소리(assets/shout/shout1.mp3 = 남과장이 고른 후보1, 0.63초, 가공 없음)를
    나레이션 맨 앞에 붙인다. 본문 TTS 에는 "잠깐!" 을 보내지 않으므로(tts_lines) 두 번 들리지 않는다.
    끄려면 "shout_first": false, 다른 소리 파일은 "shout_file"."""
    if not shout_on(ep):
        return mp3, al
    voice_id, model = ep.get("voice_id", VOICE_ID), ep.get("voice_model", VOICE_MODEL)
    stext = ep.get("shout_text", "[shouts][urgent] 잠깐!!")
    sp = spoken_lines(ep)
    mk = f"{out_dir}/shout_done.txt"
    fixed = ep.get("shout_file", SHOUT_ASSET)
    marker = json.dumps([voice_id, model, os.path.basename(fixed), ep.get("voice_settings"), sp[:-1]], ensure_ascii=False)
    if os.path.exists(mk) and open(mk).read() == marker:
        return mp3, al
    # 붙이기 전 본문(잠깐 없는 나레이션)을 보관해 두면 다른 "잠깐" 소리로 바꿀 때 나레이션을 다시 만들지 않아도 된다(크레딧 0)
    bk, bm, ba = f"{out_dir}/body_key.txt", f"{out_dir}/voice_body.mp3", f"{out_dir}/align_body.json"
    vk = open(f"{out_dir}/voice_key.txt").read() if os.path.exists(f"{out_dir}/voice_key.txt") else ""
    if os.path.exists(bk) and open(bk).read() == vk and os.path.exists(bm) and os.path.exists(ba):
        shutil.copy(bm, mp3)
        al = json.load(open(ba))
    else:
        shutil.copy(mp3, bm)
        json.dump(al, open(ba, "w"), ensure_ascii=False)
        open(bk, "w").write(vk)
    ch, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    i0 = ch.index("잠")
    assert "".join(ch[i0:i0 + 4]) == SHOUT_WORD, "정렬에 '잠깐! ' 자리가 없습니다"
    j = i0 + 4                                             # 본문 첫 글자
    body_t = st[j]
    cut = max(0.0, body_t - 0.03)                          # 본문 첫 소리 직전부터 이어 붙인다
    # 남과장 확정(2026-12-22): 후보1 소리를 그대로 쓴다(assets/shout/shout1.mp3, 속도·음량 증폭 없음). 매번 새로 만들지 않아 크레딧 0.
    cost, month, log = 0, None, None
    clip = f"{out_dir}/voice_shout_trim.wav"
    env2, hop2 = _env(mp3)
    k1 = next((i for i, v in enumerate(env2) if v > max(env2) * 0.06), 0)
    cut = max(0.0, k1 * hop2 - 0.04)
    run(["ffmpeg", "-y", "-v", "error", "-i", fixed, "-ar", "44100", "-ac", "1", clip])
    na_total = duration(clip)
    j0, last, t0, speed = 0, 2, 0.0, 1.0
    na = {"characters": list("잠깐!"), "character_start_times_seconds": [0.08, 0.2, 0.36],
          "character_end_times_seconds": [0.2, 0.36, min(na_total, 0.5)]}
    clip_len = duration(clip)
    # 남과장 후보7 확정(2026-12-22): 본문 나레이션의 센 부분과 같은 크기 + 2dB 로 키워 효과음·배경음악에 묻히지 않게 한다
    import numpy as _np
    e_body, _h = _env(mp3)
    e_clip, _h2 = _env(clip)
    top_body = float(_np.percentile([v for v in e_body[:400] if v > 0], 90))
    gain = max(-6.0, min(9.0, 20 * _np.log10(top_body / max(e_clip)) + 2.0))
    gap = ep.get("shout_gap", 0.42)      # 톤이 달라 붙어 들리므로 본문과 0.42초 띄운다(2026-12-22 남과장)
    tail = f"{out_dir}/voice_after_shout.wav"
    run(["ffmpeg", "-y", "-v", "error", "-ss", str(cut), "-i", mp3, "-ar", "44100", "-ac", "1", tail])
    run(["ffmpeg", "-y", "-v", "error", "-i", clip, "-i", tail, "-filter_complex",
         f"[0:a]volume={gain:.2f}dB,alimiter=limit=0.95,apad=pad_dur={gap}[a];[a][1:a]concat=n=2:v=0:a=1",
         "-c:a", "libmp3lame", "-b:a", "128k", mp3 + ".new.mp3"])
    os.replace(mp3 + ".new.mp3", mp3)
    delta = clip_len + gap - cut                            # 본문이 뒤로 밀리는 시간
    out = {k: list(al[k]) for k in ("characters", "character_start_times_seconds", "character_end_times_seconds")}
    S2, E2 = out["character_start_times_seconds"], out["character_end_times_seconds"]
    for k in range(len(S2)):
        if k < i0:
            S2[k] = E2[k] = 0.0                            # 오디오 태그 글자(소리 안 남)
        elif k < j:
            q = j0 + (k - i0)
            q = min(q, last)
            S2[k] = max(0.0, (na["character_start_times_seconds"][q] - t0) / speed)
            E2[k] = max(S2[k], (na["character_end_times_seconds"][q] - t0) / speed)
        else:
            S2[k] += delta
            E2[k] += delta
    open(mk, "w").write(marker)
    print(f"첫 \"잠깐!\" 고정 소리(후보1) 사용: {cost} 크레딧, 앞부분 {clip_len:.2f}초, 음량 {gain:+.1f}dB")
    return mp3, out


def words_with_times(ep, align):
    """문장별 [(어절, 시작, 끝)] 목록 (원본 음성 기준). 오디오 태그 글자는 건너뛴다."""
    st, en = align["character_start_times_seconds"], align["character_end_times_seconds"]
    out, pos = [], 0
    for line, sp in zip(ep["lines"], spoken_lines(ep)):
        # 태그를 뺀 글자가 sp 의 몇 번째 글자인지 대응표를 만든다
        keep, i = [], 0
        for m in TAG_RE.finditer(sp):
            keep += list(range(i, m.start())); i = m.end()
        keep += list(range(i, len(sp)))
        clean = "".join(sp[k] for k in keep)
        off = clean.find(line["text"]) if clean != line["text"] else 0
        ws = []
        for m in re.finditer(r"\S+", line["text"]):
            a, b = pos + keep[off + m.start()], pos + keep[off + m.end() - 1]
            ws.append([m.group(), st[a], en[b]])
        out.append(ws)
        pos += len(sp) + 1
    return out


def stt_words(mp3, out_dir):
    """생성된 나레이션을 음성 인식(scribe)에 한 번 더 돌려 '실제로 말한' 단어 시간을 얻는다.
    TTS 가 주는 글자별 타이밍은 오디오 태그를 쓰면 문장 중간에서 1초가량 밀리는 일이 있어(옷장 편)
    자막이 소리와 어긋난다. 음성 인식 시간은 실제 소리 기준이라 정확하다. 결과는 build/stt.json 에 캐시."""
    cache = f"{out_dir}/stt.json"
    key = f"{out_dir}/voice_key.txt"
    if os.path.exists(cache) and os.path.exists(key) and \
            json.load(open(cache)).get("key") == open(key).read():
        return json.load(open(cache))["words"]
    boundary = "----fs" + str(int(time.time()))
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
    json.dump({"key": open(key).read(), "words": ws}, open(cache, "w"), ensure_ascii=False)
    return ws


def refine_with_stt(words, stt):
    """TTS 타이밍(words)을 음성 인식 단어 시간으로 바로잡는다. 단어 순서로 맞추고(difflib),
    못 맞춘 단어는 가장 가까운 맞춘 단어와 같은 만큼 옮겨 상대 간격을 유지한다."""
    import difflib
    norm = lambda t: re.sub(r"[^0-9A-Za-z가-힣]", "", t)
    flat = [(li, wi) for li, ln in enumerate(words) for wi in range(len(ln))]
    ours = [norm(words[li][wi][0]) for li, wi in flat]
    theirs = [norm(w[0]) for w in stt]
    shift = [None] * len(flat)
    for i, j, n in difflib.SequenceMatcher(None, ours, theirs, autojunk=False).get_matching_blocks():
        for k in range(n):
            li, wi = flat[i + k]
            shift[i + k] = stt[j + k][1] - words[li][wi][1]
    if all(x is None for x in shift):
        return words
    last = next(x for x in shift if x is not None)
    for k in range(len(shift)):
        if shift[k] is None:
            shift[k] = last
        else:
            last = shift[k]
    out = [list(map(list, ln)) for ln in words]
    for k, (li, wi) in enumerate(flat):
        w = out[li][wi]
        w[1], w[2] = w[1] + shift[k], w[2] + shift[k]
    # 같은 줄 안에서 시간이 거꾸로 가지 않게
    for ln in out:
        for a, b in zip(ln, ln[1:]):
            if b[1] < a[1]:
                b[1] = a[1]
            if b[2] < b[1]:
                b[2] = b[1]
    return [[tuple(w) for w in ln] for ln in out]


def silences(raw):
    """원본 나레이션에서 조용한 구간 [(시작, 끝)] 목록."""
    r = subprocess.run(["ffmpeg", "-nostats", "-i", raw, "-af", "silencedetect=noise=-42dB:d=0.04",
                        "-f", "null", "-"], capture_output=True, text=True)
    iv, st = [], None
    for ln in r.stderr.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", ln)
        if m:
            st = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+)", ln)
        if m and st is not None:
            iv.append((st, float(m.group(1)))); st = None
    return iv


def energy_env(raw, step=0.005):
    """원본 나레이션의 5ms 단위 소리 크기(RMS). 문장 사이 가장 조용한 지점을 찾는 데 쓴다."""
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", raw, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                       capture_output=True)
    a = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    n = int(16000 * step)
    m = len(a) // n
    return np.sqrt((a[:m * n].reshape(m, n) ** 2).mean(axis=1)), step


def cut_points(sentences, iv, env, total):
    """문장별 자를 자리 [(s0, e0)].
    음성 인식이 알려 준 단어 시작/끝 시간은 실제 소리보다 0.1~0.2초 늦거나 빠를 수 있어서, 그대로 자르면
    화면이 바뀌는 곳에서 나레이션 첫 소리가 잘려 들린다. 그래서 문장 사이는 **실제로 조용한 지점**에서 자른다:
    ① 문장 사이에 무음 구간이 있으면 그 구간 안쪽에서(끝 0.03초 여유),
    ② 없으면 인식 시간 앞뒤에서 소리가 가장 작은 지점에서 자르고 앞뒤 문장이 같은 지점을 공유한다."""
    import numpy as np
    e, st = env
    def quiet_point(lo, hi):
        a, b = max(0, int(lo / st)), min(len(e), int(hi / st) + 1)
        return (a + int(np.argmin(e[a:b]))) * st if b > a else lo
    out = []
    for k, (ws, we) in enumerate(sentences):
        # 시작 쪽
        if k == 0:
            s0 = ws - 0.15
            for a, b in iv:
                if ws - 0.6 <= b <= ws + 0.10:
                    s0 = b - 0.03
        else:
            pe = sentences[k - 1][1]
            gap = [(a, b) for a, b in iv if b >= pe - 0.25 and a <= ws + 0.10 and b <= ws + 0.25]
            if gap:
                s0 = gap[-1][1] - 0.03
            else:
                s0 = quiet_point(min(pe, ws) - 0.10, ws + 0.05)
        out.append([max(0.0, s0), None])
    for k, (ws, we) in enumerate(sentences):
        if k + 1 < len(sentences):
            ns0 = out[k + 1][0]
            gap = [(a, b) for a, b in iv if a >= we - 0.25 and b >= ns0 - 0.05 and a <= ns0 + 0.01]
            e0 = (gap[0][0] + 0.03) if gap else ns0
            out[k][1] = min(max(e0, we - 0.05), ns0 + 0.0) if not gap else min(e0, ns0)
        else:
            # 마지막 문장: 음성 인식이 알려 준 끝 시간은 말끝(길게 끄는 '요~')보다 일찍 끝나는 일이 많아서
            # 그 시간대로 자르면 "놓치지 마세요"의 끝이 잘린다. 파일 끝에 이어진 마지막 무음의 시작까지 쓴다.
            e0 = total
            if iv and iv[-1][1] >= total - 0.06:
                e0 = min(total, iv[-1][0] + 0.10)
            out[k][1] = min(total, max(e0, we + 0.12))
    # 문장은 앞 문장보다 앞에서 시작하지 않고, 최소 길이를 보장
    for k in range(len(out)):
        if k and out[k][0] < out[k - 1][1] - 1e-6:
            out[k][0] = out[k - 1][1]
        if out[k][1] < out[k][0] + 0.1:
            out[k][1] = min(total, out[k][0] + 0.1)
    return [tuple(x) for x in out]


def cut_raw(raw, cuts, out_dir):
    """"raw_cut": [[시작초, 끝초], ...] 원본 나레이션에서 그 구간을 빼고 잇는다.
    자른 소리로 음성 인식을 다시 해 자막 시간을 맞추도록 build/cut/ 에 따로 캐시한다."""
    d = f"{out_dir}/cut"
    os.makedirs(d, exist_ok=True)
    key = open(f"{out_dir}/voice_key.txt").read() + json.dumps(cuts)
    open(f"{d}/voice_key.txt", "w").write(key)
    keep, t = [], 0.0
    for a, b in sorted(cuts):
        keep.append((t, a)); t = b
    keep.append((t, duration(raw)))
    sel = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in keep)
    out = f"{d}/voice_raw_cut.mp3"
    run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-af", f"aselect='{sel}',asetpts=N/SR/TB",
         "-c:a", "libmp3lame", "-q:a", "2", out])
    return out, d


def tighten(raw, words, out_dir, gap, speed, holds=None):
    """문장별로 잘라 쉼을 gap 초로 맞춰 다시 잇고, 단어 시간도 새 타임라인으로 옮긴다.
    holds[i] > 0 이면 그 문장 뒤에 그만큼 더 쉰다(줄의 "hold_after", 29편 훅 끝 반응 영상용)."""
    holds = holds or [0] * len(words)
    parts, timing, new_words, t = [], [], [], 0.0
    total = duration(raw)
    sil_iv = silences(raw)
    cuts = cut_points([(ws[0][1], ws[-1][2]) for ws in words], sil_iv, energy_env(raw), total)
    for i, ws in enumerate(words):
        s0, e0 = cuts[i]
        p = f"{out_dir}/seg_{i:02d}.wav"
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{s0:.3f}", "-to", f"{e0:.3f}", "-i", raw,
             "-af", f"afade=t=in:d=0.008,areverse,afade=t=in:d=0.04,areverse,atempo={speed}",
             "-ar", "44100", "-ac", "1", p])
        d = duration(p)
        new_words.append([(w, t + (a - s0) / speed, t + (b - s0) / speed) for w, a, b in ws])
        timing.append((t, t + d))
        parts.append(p)
        t += d + gap + holds[i]
    sil = f"{out_dir}/gap.wav"
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
         "-t", f"{gap}", sil])
    lst = f"{out_dir}/segs.txt"
    with open(lst, "w") as f:
        for i, p in enumerate(parts):
            f.write(f"file '{os.path.abspath(p)}'\nfile '{os.path.abspath(sil)}'\n")
            if holds[i] > 0:
                hp = f"{out_dir}/hold_{i:02d}.wav"
                run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                     "-t", f"{holds[i]}", hp])
                f.write(f"file '{os.path.abspath(hp)}'\n")
    voice = f"{out_dir}/voice.wav"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, voice])
    return voice, timing, new_words


# ───────────────────────── 자막 ─────────────────────────

def ass_time(t):
    t = max(0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


_AUX = ("보", "봐", "본", "볼", "드리", "드릴", "드려", "드립", "두", "둬", "둔", "둘", "주", "줘", "준", "줄", "놓", "놔", "낸", "내", "버리", "버려", "버린", "가", "간", "갈", "갑", "갔")   # 가다: "비어 간대요", "쉬어 가는"(28편)
_CONNECT = tuple("아어여려워와해러봐줘둬놔내")


_PLACE = ("위", "밑", "옆", "앞", "뒤")   # 자리말: 앞 명사에 붙는다
_NOUN1 = ("병", "통", "컵", "함")   # 한 글자 명사: 앞 명사에 붙인다("화장품 병", 28편)


def _attach(prev, w):
    """w 를 앞 어절(prev)과 한 덩어리로 붙여야 하면 True.
    - 한 글자 꾸밈말은 뒤와 묶기("두 번", "꼭 내려", "아직 더 있습니다")
    - 명사+위·밑·옆·앞·뒤("장롱 위에", "머리 위", "소파 밑"). 이 자리말은 한 글자여도 뒤 어절에 붙이지 않는다(27편)
    - 본용언+보조용언("내려 보세요", "알려 드릴게요", "올려 두셨나요", "풀어 두세요")"""
    pw = prev[0]
    if re.search(r"[.!?,]$", pw):
        return False
    if len(pw) == 1 and pw not in _PLACE + _NOUN1:
        return True
    if w[0] in _NOUN1:
        return True
    if re.match(r"(위|밑|아래|옆|앞|뒤)(에|에서|는|엔|의|로)?[.!?,]?$", w[0]):
        return True
    if pw.endswith("지") and w[0].startswith(("마", "말", "않", "못")):   # "두지 마세요", "모으지 마세요"(부정 보조용언)
        return True
    return pw.endswith(_CONNECT) and w[0].startswith(_AUX)


def chunks(ws, max_chars=8):
    """어절을 화면에 짧게 띄울 덩어리로 묶는다. 자막은 띄어쓰기(어절) 단위로만 나누고,
    뜻이 붙어 있는 어절(한 글자 꾸밈말, 명사+위, 본용언+보조용언)은 절대 갈라 놓지 않는다
    (채널 주인·마케터 지적, 2026-12-17). 단위는 최대 2개, 약 8자까지 묶고 문장부호에서 끊는다."""
    units = []
    for w in ws:
        if units and _attach(units[-1][-1], w):
            units[-1].append(w)
        else:
            units.append([w])
    out, cur, k = [], [], 0
    for u in units:
        n = len(re.sub(r"[.!?,·]", "", "".join(x[0] for x in cur + u)))   # 문장부호는 글자 수에서 뺀다
        if cur and (n > max_chars or k >= 2):
            out.append(cur); cur, k = [], 0
        cur += u; k += 1
        if re.search(r"[.!?,]$", u[-1][0]):
            out.append(cur); cur, k = [], 0
    if cur:
        out.append(cur)
    return out


def checklist_preview_events(labels, starts, last, end, Y0, DY, FS, x, coin=()):
    """22편(채널 주인 요청, 마케터 의견 반영): 첫 번째 팁부터 세 줄을 모두 미리 보여 준다.
    세 줄 묶음은 화면 가운데, 묶음 안은 왼쪽 정렬(번호 자리 맞춤).
    지금 줄 = 노란색·굵은 테두리·1.1배 / 지나간 줄 = 흰색 보통 / 아직 안 나온 줄 = 연한 회색(#BEBEBE) 불투명·같은 테두리.
    황금동전 줄과 마지막 문장 구간은 세 줄 모두 흰색 보통. 잘난체는 굵기가 하나라 테두리 두께로 굵기 차이를 낸다."""
    ev = []
    # 황금동전 구간의 "모두 흰색"은 다음 팁이 시작하는 순간까지 이어 간다(사이 틈에 이전 상태로 돌아가지 않게)
    coin = [(a, min([s0 for s0 in starts if s0 > a], default=b)) for a, b in coin]
    cuts = sorted(set(list(starts) + [last, end] + [t for c in coin for t in c]))
    cuts = [t for t in cuts if starts[0] <= t <= end]
    for t0, t1 in zip(cuts, cuts[1:]):
        if t1 - t0 < 0.01:
            continue
        mid = (t0 + t1) / 2
        neutral = mid >= last or any(a <= mid < b for a, b in coin)
        k = sum(1 for s0 in starts if s0 <= mid) - 1          # 지금 설명 중인 항목
        for i, label in enumerate(labels):
            pos = rf"\an4\pos({x},{Y0 + DY * i})\fs{FS}"
            if neutral or i < k:
                tag = rf"{{{pos}\c&HFFFFFF&\bord7\shad6}}"
            elif i == k:
                pop = r"\fscx100\fscy100\t(0,160,\fscx116\fscy116)\t(160,280,\fscx110\fscy110)" if abs(t0 - starts[k]) < 0.01 else r"\fscx110\fscy110"
                tag = rf"{{{pos}\c&H00E5FF&\bord11\shad6{pop}}}"
            else:
                tag = rf"{{{pos}\c&HBEBEBE&\bord7\shad6}}"   # 연한 회색 불투명(회색 문·타일 위에서도 읽히게, 22편 마케터)
            fad = r"{\fad(200,0)}" if t0 == cuts[0] else ""
            ev.append(f"Dialogue: 4,{ass_time(t0)},{ass_time(t1)},Check,,0,0,0,,{tag}{fad}{label}")
    return ev


def title_events(hook, end, instant=False):
    """상단 제목: 1줄째 흰색이 위에서 미끄러져 내려오고, 2줄째 노란 큰 글씨가
    튕기듯 등장한 뒤 2초마다 살짝 두근거린다."""
    parts = hook.replace("\n", r"\N").split(r"\N")
    ev, T = [], ass_time(end)
    if len(parts) > 1:
        top, main = parts[0], " ".join(parts[1:])
        ev.append(f"Dialogue: 1,{ass_time(0)},{T},TitleTop,,0,0,0,,"
                  + (r"{\an8\pos(540,190)}" if instant else r"{\an8\move(540,120,540,190,0,260)\fad(200,0)}") + top)
    else:
        main = parts[0]
    pulse = "".join(rf"\t({t},{t+150},\fscx109\fscy109)\t({t+150},{t+320},\fscx100\fscy100)"
                    for t in range(2000, int(end * 1000) - 400, 2000))
    intro = (r"{\an8\pos(540,300)\fscx100\fscy100"
             if instant else
             r"{\an8\pos(540,300)\fscx30\fscy30\frz-8\alpha&HFF&"
             r"\t(0,60,\alpha&H00&)\t(0,220,\fscx118\fscy118\frz3)"
             r"\t(220,360,\fscx96\fscy96\frz0)\t(360,460,\fscx100\fscy100)")
    ev.append(f"Dialogue: 1,{ass_time(0 if instant else 0.12)},{T},TitleMain,,0,0,0,,"
              + intro
              + (rf"\fs{int(124 * 7.5 / len(main))}" if len(main) > 8 else "")
              + pulse + "}" + main)
    return ev


def checklist_events(ep, timing, end):
    """화면 아래쪽에 핵심 3가지를 계속 보여 준다(배경 없음).
    번호가 나올 때마다 한 줄씩 튀어나오고, 지금 설명 중인 줄은 노란색·나머지는 흰색.
    마지막 문장에서는 세 줄이 모두 노란색으로 켜진다."""
    items = ep.get("checklist")
    if not items:
        return []
    bl = [li for li, l in enumerate(ep["lines"]) if l.get("badge")]
    starts = [timing[li][0] for li in bl[:len(items)]]
    last = timing[-1][0]
    ev, Y0, DY, FS = [], 1310, 120, 96     # 3가지: 크고 왼쪽 정렬
    if len(items) > 3:                      # 5가지처럼 줄이 많으면 줄 간격·글자를 줄여 하단 버튼 위에 맞춘다
        Y0, DY, FS = 1355, 88, 72
    preview = ep.get("checklist_preview", True)   # 기본(22편부터, 채널 주인 지시): 첫 팁부터 세 줄 미리 표시 + 지금 줄 강조
    if preview and len(items) <= 3:
        Y0, DY, FS = 1375, 110, 72          # 나레이션 자막과 100px 이상 띄우고, 행동까지 쓴 줄이 화면 안에 들어오게
    Y0 = ep.get("checklist_y0", Y0)         # 나레이션 자막과 간격을 더 띄우려면 키운다(21편: 1375)
    DY = ep.get("checklist_dy", DY)
    FS = ep.get("checklist_fs", FS)         # 행동까지 쓴 긴 줄(22편)은 글자를 조금 줄인다
    fs = rf"\fs{FS}"
    # 덩어리 전체는 화면 가운데, 글자는 왼쪽 정렬: 가장 긴 줄 너비를 재서 왼쪽 시작점을 정한다
    if ep.get("checklist_num", "1." if preview else None) == "1.":     # "1. 빈 상자" 꼴(21편, 채널 주인 요청). 기본은 "01  빈 상자"
        labels = [f"{i + 1}. {t}" for i, t in enumerate(items)]
    else:
        labels = [f"{i + 1:02d}  {t}" for i, t in enumerate(items)]
    try:
        from PIL import ImageFont
        fdir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")
        fpath = os.path.join(fdir, "JalnanGothic.otf")
        # libass 가 그린 잘난체는 PIL 같은 크기보다 약 0.84배 폭이다(21편 화면에서 실측: \fs96 "3. 공구·가위 내리기" = 825px).
        # 예전 환산식(FS²/(ascent+descent))은 폭을 0.65배로 작게 잡아 긴 줄이 오른쪽으로 넘쳤다.
        font = ImageFont.truetype(fpath, max(1, round(FS * 0.84)))
        maxw = max(font.getlength(l) for l in labels) + 20     # 테두리 두께 포함
    except Exception:
        maxw = max(len(l) for l in labels) * FS * 0.95
    if maxw > 1080 - 80:                    # 화면 양 끝 40px 안쪽에 들어오도록 글자를 줄인다
        FS = int(FS * (1080 - 80) / maxw)
        fs = rf"\fs{FS}"
        maxw = 1080 - 80
    if preview:
        coin = [timing[li] for li, l in enumerate(ep["lines"])
                if "coin" in l.get("sfx", []) and ep.get("checklist_coin_neutral", False)]   # 기본: 동전 장면에서도 직전 상태 유지(22편, 채널 주인). true면 3줄 모두 흰색
        return checklist_preview_events(labels, starts, last, end, Y0, DY, FS, int(540 - maxw / 2), coin)
    x = int(ep.get("checklist_x", 540 - maxw / 2))   # 숫자면 왼쪽 시작점 고정(오른쪽 좋아요 버튼 피하기, 22편: 50)
    for i, (txt, s0) in enumerate(zip(items, starts)):
        y = Y0 + DY * i
        label = labels[i]
        nxt = starts[i + 1] if i + 1 < len(starts) else last
        pop = (rf"{{\an4\move({x},{y + 40},{x},{y},0,160)\fscx70\fscy70\fad(60,0)"
               r"\t(0,160,\fscx112\fscy112)\t(160,260,\fscx100\fscy100)\c&H00E5FF&" + fs + "}")
        ev.append(f"Dialogue: 4,{ass_time(s0)},{ass_time(nxt)},Check,,0,0,0,,{pop}{label}")
        if nxt < last:
            ev.append(f"Dialogue: 4,{ass_time(nxt)},{ass_time(last)},Check,,0,0,0,,"
                      rf"{{\an4\pos({x},{y})\c&HFFFFFF&{fs}}}{label}")
        ev.append(f"Dialogue: 4,{ass_time(last)},{ass_time(end)},Check,,0,0,0,,"
                  rf"{{\an4\pos({x},{y})\c&H00E5FF&{fs}\t(0,140,\fscx108\fscy108)\t(140,260,\fscx100\fscy100)}}{label}")
    return ev


def make_ass(ep, timing, words, end, path):
    YEL, WHT = r"{\c&H00E5FF&}", r"{\c&HFFFFFF&}"
    ev = []
    for li, (line, ws) in enumerate(zip(ep["lines"], words)):
        keys = {k for h in line.get("highlight", []) for k in h.split()}
        alert = None
        if li == 0 and ep.get("alert_word", True) and len(ws) > 1 and ws[0][0].startswith("잠깐"):
            alert, ws = ws[0], ws[1:]          # "잠깐!"은 따로 크고 눈에 띄게(후킹)
        elif li == 0 and ep.get("alert_text"):  # 나레이션에는 없고 화면에만 큰 글자("잠깐!")를 0.05~0.8초 띄운다(30편 마른꽃)
            alert = (ep["alert_text"], 0.1, 0.8)
        # "sub_break_before": ["꺼내"] → 그 단어 앞에서 자막을 끊는다(한 덩어리로 읽히는 말을 붙여 두려고, 24편 마케터)
        brk, segs = set(line.get("sub_break_before", [])), [[]]
        for w in ws:
            if segs[-1] and w[0] in brk:
                segs.append([])
            segs[-1].append(w)
        cs = [c for sg in segs for c in chunks(sg, ep.get("sub_max_chars", 7))]   # 7자: 오른쪽 좋아요·댓글 버튼에 덜 가리게
        if alert:
            a0 = max(0.0, alert[1] - 0.08)
            a1 = max(a0 + 0.6, (cs[0][0][1] - 0.05) if cs else alert[2] + 0.5)
            if cs:
                a1 = min(a1, cs[0][0][1] - 0.05)
            if ep.get("alert_text"):
                a0, a1 = 0.05, 0.85
            hit = (r"{\an5\pos(540,860)\fscx300\fscy300\frz-8\alpha&HFF&"
                   r"\t(0,50,\alpha&H00&)\t(0,110,\fscx100\fscy100\frz5)"
                   r"\t(110,170,\fscx118\fscy118\frz-3)\t(170,260,\fscx100\fscy100\frz0)"
                   r"\t(a1,a2,\fscx106\fscy106)}")
            # 뒤 글로우(빨간 빛 번짐) + 앞 글자(빨강 + 두꺼운 흰 테두리 + 그림자)
            glow = hit.replace("a1,a2", "300,420").replace("{", r"{\bord44\3c&H0000FF&\blur22\1c&H0000FF&", 1)
            ev.append(f"Dialogue: 5,{ass_time(a0)},{ass_time(a1)},Alert,,0,0,0,,{glow}{alert[0]}")
            ev.append(f"Dialogue: 6,{ass_time(a0)},{ass_time(a1)},Alert,,0,0,0,,{hit.replace('a1,a2', '300,420')}{alert[0]}")
        for ci, c in enumerate(cs):
            s = c[0][1] - 0.05
            e = cs[ci + 1][0][1] - 0.05 if ci + 1 < len(cs) else timing[li][1] + 0.15
            txt = " ".join((YEL + w + WHT) if (w in keys or w.rstrip(".,!?") in keys) else w
                           for w, _, _ in c)
            pop = r"{\fscx72\fscy72\t(0,90,\fscx112\fscy112)\t(90,170,\fscx100\fscy100)}"
            ev.append(f"Dialogue: 2,{ass_time(s)},{ass_time(e)},Word,,0,0,0,,{pop}{txt}")
        if line.get("badge"):
            s, e = timing[li][0], timing[li][1] + 0.1
            b = line["badge"]
            dy = line.get("badge_dy", 0)      # 사진 속 핵심 사물이 번호에 가리면 아래(+)로 내린다
            # 번호: 배경 없이 잘난체 노란 큰 숫자. 위에서 떨어지며 흰색→노란색으로 번쩍,
            # 살짝 튕긴 뒤 좌우로 한 번 흔들린다. 위에 작은 'POINT' 라벨이 뒤따라 나온다.
            ev.append(f"Dialogue: 3,{ass_time(s)},{ass_time(e)},Badge,,0,0,0,,"
                      rf"{{\an5\move(540,{560+dy},540,{770+dy},0,220)\fad(0,150)\c&HFFFFFF&"
                      r"\fscx150\fscy150\frz-20"
                      r"\t(0,220,\fscx92\fscy92\frz6)\t(220,330,\fscx108\fscy108\frz0)"
                      r"\t(330,420,\fscx100\fscy100)\t(120,300,\c&H00E5FF&)"
                      r"\t(800,950,\frz-5)\t(950,1100,\frz4)\t(1100,1250,\frz0)}" + b)
            ev.append(f"Dialogue: 3,{ass_time(s + 0.18)},{ass_time(e)},BadgeLabel,,0,0,0,,"
                      rf"{{\an5\pos(540,{600+dy})\fad(80,150)\fscx60\fscy60"
                      r"\t(0,160,\fscx110\fscy110)\t(160,260,\fscx100\fscy100)}POINT")
    ev += checklist_events(ep, timing, end)
    # 마지막 장면 댓글 유도 한 줄(음성 없음, 2026-12-18 채널 주인: 23편부터 시험). 화면 가운데 위쪽, 흰 글자.
    cap = ep.get("outro_caption")
    if cap and timing:
        s = timing[-1][0]
        # 나레이션 자막(132)의 약 75% 크기, 두 줄이면 첫 줄은 노란색(23·24편 마케터: 어르신이 놓치지 않게)
        lines_c = cap.split(r"\N")
        if len(lines_c) > 1:
            cap = YEL + lines_c[0] + WHT + r"\N" + r"\N".join(lines_c[1:])
        ev.append(f"Dialogue: 3,{ass_time(s + 0.3)},{ass_time(end)},BadgeLabel,,0,0,0,,"
                  rf"{{\an5\pos(540,{ep.get('outro_caption_y', 720)})\fnBlack Han Sans\fs{ep.get('outro_caption_fs', 100)}\fsp0\bord10\shad5\fad(200,0)\fscx60\fscy60"
                  r"\t(0,180,\fscx110\fscy110)\t(180,300,\fscx100\fscy100)}" + cap)
    hook = ep.get("hook_title")
    if hook:
        ev += title_events(hook, end, ep.get("title_instant", False))
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Word,Black Han Sans,132,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,10,5,5,60,60,0,1
Style: Alert,Jalnan Gothic,250,&H00303BFF,&H00FFFFFF,&H00FFFFFF,&HC8000000,0,0,0,0,100,100,0,0,1,22,12,5,40,40,0,1
Style: Badge,Jalnan Gothic,240,&H0000E5FF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,14,10,5,40,40,0,1
Style: BadgeLabel,Jalnan Gothic,68,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,4,0,1,8,6,5,40,40,0,1
Style: Check,Jalnan Gothic,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,9,6,5,40,40,0,1
Style: TitleTop,Jalnan Gothic,78,&H00FFFFFF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,8,6,8,40,40,0,1
Style: TitleMain,Jalnan Gothic,124,&H0000E5FF,&H00FFFFFF,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,11,8,8,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    # Word 스타일: 화면 정중앙보다 약간 아래
    body = "\n".join(ev).replace(",Word,,0,0,0,,", ",Word,,0,0,0,,{\\pos(540,1180)}")
    open(path, "w", encoding="utf-8").write(head + body + "\n")


# ───────────────────────── 영상 ─────────────────────────

def shot_filter(i, d, line, t0=0.0):
    """세로 크롭 → 컷 시작 줌 펀치(1.2→1.0) 후 아주 천천히 줌인 → 흰 플래시."""
    zoom = ("if(lt(on,7),1.22-0.22*on/7,1+0.0016*(on-7))" if line.get("punch", True)
            else "1+0.0012*on")
    if i == 0 and line.get("zoomin"):      # 첫 효과음에 맞춰 확 줌인(0.3초)하고 그 크기에서 천천히 더 들어감
        n = int(FPS * 0.3)
        zoom = f"1+0.0012*on+0.24*sin(PI/2*min(on/{n},1))"
    elif i == 0 and line.get("zoompulse"):   # 첫 효과음에 맞춰 확 줌인했다가 줌아웃(0.6초)
        n = int(FPS * 0.6)
        zoom = f"1+0.0012*on+0.22*sin(PI*min(on/{n},1))"
    f = (f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
         f"fps={FPS},setsar=1,"
         f"zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={W}x{H}:fps={FPS},"
         f"eq=contrast=1.06:saturation=1.15")
    if line.get("shake"):      # shake: true = 이 줄 내내, 숫자 = 영상 처음 N초 동안만
        sec = line["shake"] if isinstance(line["shake"], (int, float)) and not isinstance(line["shake"], bool) else 1e9
        if t0 < sec:
            on = f"lt(t+{t0:.3f},{sec})"
            amp = line.get("shake_amp", 12)   # 흔들림 세기(px). 가볍게는 6
            f += (f",pad={W+40}:{H+40}:20:20,"
                  f"crop={W}:{H}:x='20+{amp}*if({on},sin(t*53),0)':y='20+{amp}*if({on},cos(t*47),0)'")
    if i > 0 and line.get("cut_flash", True):   # 같은 사진의 다른 구도로 넘어갈 땐 false(팁 설명 중 번쩍임 방지, 22편 마케터)
        f += ",fade=t=in:st=0:d=0.10:color=white"
    elif line.get("flash"):      # 첫 컷: 효과음과 함께 흰색에서 번쩍 밝아지며 시작(흔들림 대신)
        f += ",fade=t=in:st=0:d=0.30:color=white"
    return f + f",trim=duration={d:.3f},setpts=PTS-STARTPTS[v{i}]"


def lufs(path):
    """파일 전체의 평균 음량(LUFS)."""
    r = subprocess.run(["ffmpeg", "-nostats", "-i", path, "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else -20.0


def add_bgm(video, ep, cache, end, out):
    """마지막 단계: 배경음악을 곡 처음부터 '그대로' 깐다.
    자르거나 이어 붙이지 않고, 말할 때 줄이지도(덕킹) 않고, 음량도 실시간으로 바꾸지 않는다.
    곡 전체 음량을 한 번 재서 고정 이득만 준다. 영상이 끝나는 마지막 1.5초만 부드럽게 줄인다."""
    url = ep.get("bgm", DEFAULT_BGM)
    bgm = fetch(url, f"{cache}/bgm_{os.path.basename(url)}")
    gain = ep.get("bgm_lufs", -24) - lufs(bgm)        # 나레이션(-16)보다 약 8dB 아래
    loop = ["-stream_loop", "-1"] if duration(bgm) < end else []   # 곡이 영상보다 짧을 때만 반복
    fade_in = ep.get("bgm_fadein", 0)       # 초: 작게 시작해 이 시간 동안 점점 커진다
    ramp = ""
    if fade_in:
        st = ep.get("bgm_start", 0.12)       # 시작 음량(1.0 = 최종 음량)
        ramp = f"volume='{st}+(1-{st})*min(t/{fade_in},1)':eval=frame,"
    intro_db = 0 if fade_in else ep.get("bgm_intro_db", 6)   # 시작 구간은 더 크게 들리게(기본 +6dB)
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


def render(ep, ep_dir, cache, fonts):
    out_dir = f"{ep_dir}/build"
    os.makedirs(out_dir, exist_ok=True)
    raw, align = tts(ep, out_dir, os.path.join(os.path.dirname(cache), "credits_log.json"))
    raw, align = shout_first(ep, out_dir, raw, align, os.path.join(os.path.dirname(cache), "credits_log.json"))
    json.dump(align, open(f"{out_dir}/align.json", "w"), ensure_ascii=False)
    stt_dir = out_dir
    if ep.get("raw_cut"):      # TTS 가 단어를 두 번 읽는 등 군더더기를 낸 구간을 원본에서 잘라 낸다(크레딧 0)
        raw, stt_dir = cut_raw(raw, ep["raw_cut"], out_dir)
    base_words = words_with_times(ep, align)
    try:
        base_words = refine_with_stt(base_words, stt_words(raw, stt_dir))
    except Exception as e:      # 음성 인식이 안 되면 TTS 타이밍을 그대로 쓴다
        print("경고: 음성 인식 보정 실패, TTS 타이밍 사용:", e)
    voice, timing, words = tighten(raw, base_words, out_dir,
                                   ep.get("gap", 0.12), ep.get("voice_speed", 1.0),
                                   [l.get("hold_after", 0) for l in ep["lines"]])
    pad = ep.get("intro_pad", 0)
    if pad:
        timing = [(a + pad, b + pad) for a, b in timing]
        words = [[(w, a + pad, *rest) for (w, a, *rest) in ln] for ln in words]
    end = timing[-1][1] + 0.8
    starts = [s for s, _ in timing] + [end]
    starts[0] = 0.0
    # 한 문장에 영상을 여러 개 주면 빠르게 잘라 붙인다(초반 몰입용 몽타주)
    shots = []
    for li, line in enumerate(ep["lines"]):
        clips = line["clip"] if isinstance(line["clip"], list) else [line["clip"]]
        total = starts[li + 1] - starts[li]
        # "clip_secs": [null, null, 1.6] 처럼 컷마다 길이를 정할 수 있다(null 은 남은 시간을 나눔). 29편 훅 끝 반응 영상용
        secs = line.get("clip_secs") or [None] * len(clips)
        fixed = sum(x for x in secs if x)
        free = [x for x in secs if not x]
        seg = (total - fixed) / len(free) if free else 0
        for ci, c in enumerate(clips):
            shots.append((c, secs[ci] or seg, line, li == 0 and ci == 0))
    n = len(shots)
    inputs, filters = [], []
    t_acc = 0.0
    for i, (c, d, line, first) in enumerate(shots):
        if c == "react:auto":
            c = pick_reaction(ep_dir)
        cid, cstart = (c.split("@", 1) if isinstance(c, str) and "@" in c else (c, None))
        src = source(cid, cache, ep_dir)           # "px390367@0.3" 처럼 적으면 그 영상만 해당 초부터 쓴다
        inputs += ["-stream_loop", "-1", "-ss", str(float(cstart) if cstart is not None else line.get("start", 0.3)),
                   "-t", f"{d + 0.1:.3f}", "-i", src]
        filters.append(shot_filter(i, d, line, t_acc))
        t_acc += d
    ass = f"{out_dir}/subs.ass"
    make_ass(ep, timing, words, end, ass)
    filters.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[cat]")
    # 하단 진행 바
    inputs += ["-f", "lavfi", "-i", f"color=c=0xFFE500:s={W}x14:r={FPS}:d={end:.3f}"]
    # 노란 진행 바는 2026-12-22 남과장 요청으로 기본 끔(켜려면 "progress_bar": true)
    if ep.get("progress_bar", False):
        filters.append(f"[cat][{n}:v]overlay=x='-w+w*t/{end:.3f}':y={H-14}:shortest=1,"
                       f"subtitles={ass}:fontsdir={fonts}[vout]")
    else:
        filters.append(f"[cat]subtitles={ass}:fontsdir={fonts}[vout]")
    # 오디오 1단계: 나레이션 + 효과음 (배경음악은 마지막 단계에서 따로 붙인다)
    ai = n + 1
    inputs += ["-i", voice]
    vgain = -16 - lufs(voice)          # 나레이션을 -16 LUFS 로 (고정 이득, 출렁임 없음)
    mix, k = [f"[vo]"], ai + 1
    dly = f"adelay={int(pad * 1000)}|{int(pad * 1000)}," if pad else ""
    filters.append(f"[{ai}:a]{dly}apad=whole_dur={end:.3f},volume={vgain:.2f}dB[vo]")
    t = 0.0
    for i, (c, d, line, first) in enumerate(shots):   # 몽타주 컷마다 짧은 휙 소리
        if i and line is shots[i - 1][2]:
            inputs += ["-i", sfx("whoosh", cache)]
            dl = max(0, int((t - 0.2) * 1000))
            filters.append(f"[{k}:a]volume=0.5,adelay={dl}|{dl}[s{k}]")
            mix.append(f"[s{k}]"); k += 1
        t += d
    for i, line in enumerate(ep["lines"]):
        for name in line.get("sfx", ["whoosh"] if i > 0 else []):
            inputs += ["-i", sfx(name, cache)]
            delay = max(0, int((starts[i] - (0.25 if name == "whoosh" else 0)) * 1000))
            vol = {"whoosh": 0.5, "pop": 0.7, "bell": 0.45, "coin": 0.6, "doong": 0.95, "dung": 0.85}.get(name, 1.0)
            if i == 0 and name.startswith("file:") and shout_on(ep):
                vol = 0.3                      # 첫 "잠깐!" 소리가 효과음에 묻히지 않게 효과음은 낮춘다(2026-12-22)
            filters.append(f"[{k}:a]volume={vol},adelay={delay}|{delay}[s{k}]")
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
    return out


if __name__ == "__main__":
    ep_path = os.path.abspath(sys.argv[1])
    here = os.path.dirname(os.path.abspath(__file__))
    ep_dir = os.path.dirname(ep_path)
    work = os.environ.get("SHORTS_WORK") or os.path.dirname(os.path.dirname(ep_dir))
    ep = json.load(open(ep_path, encoding="utf-8"))
    rot_path = f"{work}/bgm_rotation.json"
    if ep.get("bgm") == "rotate" and os.path.exists(rot_path):
        # 배경음악 돌려쓰기: "bgm": "rotate" 로 적었을 때만 다음 곡을 골라 episode.json 에 기록한다(기본은 Monkeys)
        rot = json.load(open(rot_path, encoding="utf-8"))
        tr = rot["tracks"][rot["next"] % len(rot["tracks"])]
        ep["bgm"], ep["bgm_name"] = tr["url"], tr["name"]
        rot["next"] = (rot["next"] + 1) % len(rot["tracks"])
        json.dump(rot, open(rot_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        json.dump(ep, open(ep_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("배경음악:", tr["name"])
    render(ep, ep_dir, f"{work}/.cache", os.path.join(os.path.dirname(here), "fonts"))
