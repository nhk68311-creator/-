# 자동 복사본 — 직접 고치지 마세요. 원본: 저장소 shorts_core/core.py, 갱신: python3 shorts_core/sync.py
"""쇼츠 채널 공통 엔진 (shorts_core).

여러 채널(풍수야 놀자, 사이다 스토리, 웃긴 사연 …)의 제작 스크립트가 함께 쓰는 기능을 한곳에 모았다:
명령 실행, 영상·효과음 내려받기(Mixkit/Pixabay), 크레딧 기록, STT 자막 보정, 문장 경계 자르기,
자막 시간 형식, 단어 묶기, 상단 제목, 음량 측정.

**원본은 저장소의 shorts_core/core.py 하나뿐이다.** 각 스킬의 scripts/shorts_core.py 는
`python3 shorts_core/sync.py` 가 만드는 복사본이다(스킬을 .skill 로 따로 묶어도 혼자 돌아가게 하려고).
복사본을 직접 고치지 말고 원본을 고친 뒤 sync.py 를 돌린다.

채널별로 다른 것(목소리, BGM, 마무리 문구, 화면 구성)은 각 스킬의 제작 스크립트와 channels.json 에 둔다.
"""
import base64, glob, json, os, re, subprocess, sys, time, urllib.parse, urllib.request

W, H, FPS = 1080, 1920, 30
UA = {"User-Agent": "Mozilla/5.0"}
SFX = {"whoosh": 1491, "pop": 2357, "bell": 600, "coin": 1936}   # Mixkit 무료 효과음 ID

# ElevenLabs 크레딧은 **계정 하나를 모든 채널이 나눠 쓴다.** 그래서 예산은 채널별이 아니라
# 저장소 안 모든 채널의 credits_log.json 을 더한 값으로 확인한다.
MONTHLY_BUDGET = 27000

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


def account_credits(log_path, month):
    """이번 달 모든 채널이 쓴 크레딧 합계. 채널 작업 폴더는 저장소 최상위 아래에 나란히 있다
    (fengshui_shorts/, cider_story/, …). 이 채널의 기록(log_path)은 따로 읽으므로 빼고 더한다."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(log_path)))
    total = 0
    for p in glob.glob(os.path.join(root, "*", "credits_log.json")):
        if os.path.abspath(p) == os.path.abspath(log_path):
            continue
        try:
            total += json.load(open(p)).get(month, {}).get("credits", 0)
        except (OSError, ValueError):
            pass
    return total


def spend(n, log_path):
    """이번 달 사용량을 기록하고, 모든 채널 합계가 예산을 넘으면 멈춘다."""
    import datetime
    month = datetime.date.today().strftime("%Y-%m")
    log = json.load(open(log_path)) if os.path.exists(log_path) else {}
    m = log.setdefault(month, {"credits": 0, "videos": 0})
    others = account_credits(log_path, month)
    if others + m["credits"] + n > MONTHLY_BUDGET:
        sys.exit(f"이번 달 나레이션 예산 초과(모든 채널 합계): 다른 채널 {others} + 이 채널 {m['credits']} + {n} > {MONTHLY_BUDGET}")
    return log, month
