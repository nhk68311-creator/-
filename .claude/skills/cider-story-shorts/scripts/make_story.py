#!/usr/bin/env python3
"""사이다 스토리 쇼츠 자동 제작기 (풍수 채널 make_short.py 에서 필요한 부분을 가져와 새로 구성).

episode.json 하나로 다음을 자동 처리한다.
  1) 줄마다 목소리가 다른 ElevenLabs 나레이션(줄 단위 생성·캐시: 고친 줄만 크레딧 소모)
  2) 음성 인식(STT)으로 실제 말한 시간에 자막 보정, 문장 경계는 실제 조용한 지점에서 절단
  3) 1080x1920 편집: 어둡게 깐 분위기 영상 + 메신저 말풍선/메일 카드 + 단어 팝업 자막 + 효과음 + BGM

사용법:  python3 make_story.py <작업폴더>/episodes/01_제목/episode.json
  작업폴더(episodes 의 상위 폴더)에 .cache/ 와 credits_log.json 이 생긴다. 환경변수 SHORTS_WORK 로 바꿀 수 있다.
"""
import base64, hashlib, json, os, re, subprocess, sys, time, urllib.parse, urllib.request

W, H, FPS = 1080, 1920, 30
UA = {"User-Agent": "Mozilla/5.0"}

# 채널 고정 설정 ─ 에피소드마다 바꾸지 않는다. (풍수 채널의 Jisoo iWLjl1zCuqXRkW6494ve 와는 다른 목소리)
VOICES = {   # 인물 → ElevenLabs voice_id. 줄의 "voice" 에 인물 키를 적는다(기본 narr). 한 줄에는 한 사람만.
    "narr": "iWLjl1zCuqXRkW6494ve",   # Jisoo — 나레이션 + 주인공 '나'(사용자가 메인 목소리로 지정)
    "me": "iWLjl1zCuqXRkW6494ve",     # 주인공 '나'의 대사(나레이션과 같은 Jisoo, 자막 색만 다름)
    "boss": "WljUh3o3vLXypXEdZo4j",   # Jaeyoon — 30대 중반 남성(팀장·상사 역)
    "ceo": "wzMVIc8FAFmgMxFpN0uM",    # Deok pal — 굵고 거친 중년 남성(대표·어른 역)
}
VOICE_MODEL = "eleven_v3"
DEFAULT_BGM = "https://assets.mixkit.co/music/188/188.mp3"   # Mixkit 'Echoes' (출처 표기 불필요)
CLOSING = "속이 뻥 뚫리셨다면, 구독과 좋아요 부탁드려요!"      # 채널 고정 마무리 문구(사용자 확정)
MAX_CHARS_PER_VIDEO = 450     # 약 60초 안전선
MAX_SECONDS = 60
MONTHLY_BUDGET = 27000
SPEAKER_COLOR = {"narr": r"{\c&HFFFFFF&}", "me": r"{\c&HB4FFB4&}", "boss": r"{\c&H8080FF&}", "ceo": r"{\c&HFFC878&}"}   # 흰색 / 연한 빨강(팀장) / 연한 파랑(대표)
SFX = {"whoosh": 1491, "pop": 2357, "bell": 600, "coin": 1936}


_search_cache, _used = {}, set()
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


def spend(n, log_path):
    """이번 달 사용량을 기록하고 예산을 넘으면 멈춘다."""
    import datetime
    month = datetime.date.today().strftime("%Y-%m")
    log = json.load(open(log_path)) if os.path.exists(log_path) else {}
    m = log.setdefault(month, {"credits": 0, "videos": 0})
    if m["credits"] + n > MONTHLY_BUDGET:
        sys.exit(f"이번 달 나레이션 예산 초과: 사용 {m['credits']} + {n} > {MONTHLY_BUDGET}")
    return log, month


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


def ass_time(t):
    t = max(0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


_AUX = ("보", "봐", "본", "볼", "드리", "드릴", "드려", "드립", "두", "둬", "둔", "둘", "주", "줘", "준", "줄", "놓", "놔", "낸", "내", "버리", "버려", "버린")
_CONNECT = tuple("아어여려워와해러봐줘둬놔내")


def _attach(prev, w):
    """w 를 앞 어절(prev)과 한 덩어리로 붙여야 하면 True.
    - 한 글자 꾸밈말은 뒤와 묶기("두 번", "꼭 내려", "아직 더 있습니다")
    - 명사+위("장롱 위에", "머리 위")
    - 본용언+보조용언("내려 보세요", "알려 드릴게요", "올려 두셨나요", "풀어 두세요")"""
    pw = prev[0]
    if re.search(r"[.!?,]$", pw):
        return False
    if len(pw) == 1:
        return True
    if re.match(r"위(에|에서|는|엔|의|로)?[.!?,]?$", w[0]):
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


def title_events(hook, end):
    """상단 제목: 1줄째 흰색이 위에서 미끄러져 내려오고, 2줄째 노란 큰 글씨가
    튕기듯 등장한 뒤 2초마다 살짝 두근거린다."""
    parts = hook.replace("\n", r"\N").split(r"\N")
    ev, T = [], ass_time(end)
    if len(parts) > 1:
        top, main = parts[0], " ".join(parts[1:])
        ev.append(f"Dialogue: 1,{ass_time(0)},{T},TitleTop,,0,0,0,,"
                  r"{\an8\move(540,120,540,190,0,260)\fad(200,0)}" + top)
    else:
        main = parts[0]
    pulse = "".join(rf"\t({t},{t+150},\fscx109\fscy109)\t({t+150},{t+320},\fscx100\fscy100)"
                    for t in range(2000, int(end * 1000) - 400, 2000))
    ev.append(f"Dialogue: 1,{ass_time(0.12)},{T},TitleMain,,0,0,0,,"
              r"{\an8\pos(540,300)\fscx30\fscy30\frz-8\alpha&HFF&"
              r"\t(0,60,\alpha&H00&)\t(0,220,\fscx118\fscy118\frz3)"
              r"\t(220,360,\fscx96\fscy96\frz0)\t(360,460,\fscx100\fscy100)"
              + (rf"\fs{int(124 * 7.5 / len(main))}" if len(main) > 8 else "")
              + pulse + "}" + main)
    return ev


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
    if url.startswith("file:"):      # 작업 폴더의 music/ 에 둔 파일(예: file:브금대통령_BlackComedy.mp3)
        bgm = os.path.join(os.path.dirname(os.path.abspath(cache)), "music", url[5:])
        if not os.path.exists(bgm):
            print(f"⚠ BGM 파일이 없어 기본곡으로 대신합니다: {bgm}")
            url = DEFAULT_BGM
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
            print(f"  줄 {i:02d} 나레이션: {cost} 크레딧 (이번 달 {log[month]['credits']}/{MONTHLY_BUDGET})")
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
