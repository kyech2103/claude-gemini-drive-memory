"""AI 브레인 자동화 (LLM 호출 없음)
sync : 끝난 Claude Code·Antigravity 대화를 inbox에 저장하고 찾기용 색인을 다시 만든다 (작업 스케줄러, 15분마다)
find : 질문이나 핵심어로 기억을 한 번에 찾는다 (/hhh가 쓴다)
"""
import collections, datetime, glob, html, json, math, os, re, sys, time, urllib.request, zipfile

VERSION = '1.4.0'     # 정식 버전을 낼 때 태그와 같은 숫자로 올린다
REPO = 'kyech2103/claude-gemini-drive-memory'

HOME = os.path.expanduser('~')
HERE = os.environ.get('BRAIN_STATE') or os.path.dirname(os.path.abspath(__file__))
B = os.environ.get('BRAIN_DIR') or '{{BRAIN}}'
SINCE = '{{SINCE}}'    # 이보다 오래된 대화는 가져오지 않는다
STATE, INDEX, RECENT, OLD, UPDATE = (f'{HERE}/{n}.json' for n in ('state', 'index', 'recent', 'archive', 'update'))
KST = datetime.timezone(datetime.timedelta(hours=9))
IDLE = 30 * 60          # 이만큼 조용하면 대화가 끝난 것으로 본다
MIN_ANSWER = 200        # 새 답변이 이보다 짧으면 저장할 내용이 없다고 본다
ASK_MAX, ANSWER_MAX = 1500, 3500
SECOND, ALIAS = 0.85, 8  # 두 번째 주제 비율, 별칭 일치 가산점

# ---------- 저장 금지 정보 ----------
SECRETS = [
    (r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|$)', '[키 삭제]'),
    (r'\b(sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|glpat-[\w-]{20,}|npm_\w{30,}|hf_\w{30,}|[sr]k_(?:live|test)_\w{16,}|dop_v1_\w{40,}|AIza[\w-]{30,}|AQ\.[\w-]{20,}|xox[abprs]-[\w-]{10,}|AKIA[A-Z0-9]{16}|sb_secret_\w+|sbp_\w{20,}|GOCSPX-[\w-]+|ya29\.[\w.-]+|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+)', '[키 삭제]'),
    (r'(?i)((?:비밀번호|비번|패스워드|password|passwd|passcode|api[_ -]?key|secret|token|토큰)(?:은|는|이|가|를|을)?[\s"\'`*:=(]{1,6})(?=[^\s"\'`,)]*\d)(?!\d{1,3}(?!\d))(?!\d+(?:개|만|자|회|번|k\b|,\d))[!-~]{4,}', r'\1[삭제]'),
    (r'(?i)(\bbearer\s+)[\w.~+/=-]{20,}', r'\1[삭제]'),
    (r'(\b[a-z][a-z0-9+.-]*://[^\s/:@"\'`<>]*:)[^\s/@"\'`<>]+(?=@)', r'\1[삭제]'),  # 주소에 적힌 비밀번호. 예: postgres://아이디:비밀번호@서버
    (r'(?<!\d)\d{6}-?[1-8]\d{6}(?!\d)', '[주민번호 삭제]'),
    (r'(?<!\d)(?:\d{4}[ -]){3}\d{4}(?!\d)', '[카드번호 삭제]'),
    (r'(계좌[^\n\d]{0,20})\d[\d-]{8,}\d', r'\1[삭제]'),
    (r'[가-힣]+(?:시|도|군|구)\s[가-힣0-9\s]{0,20}[가-힣0-9]+(?:로|길)\s?\d+(?:-\d+)?(?:[ ,]+\d+동)?(?:[ ,]*\d+호)?', '[주소 삭제]'),
]
def clean(s, known=()):
    for v in known: s = s.replace(v, '[삭제]')
    for p, r in SECRETS: s = re.sub(p, r, s, flags=re.S)
    return s

def passwords(s):  # 비밀번호로 한 번 나온 값은 문장이 달라도 대화 전체에서 지운다
    p = next(p for p, _ in SECRETS if '비밀번호' in p)
    vals = (re.split(r'[`"\'*,)]', m[0][len(m[1]):])[0] for m in re.finditer(p, s))
    return {v for v in vals if len(v) >= 6}

# ---------- 대화 읽기: [(id, 시각, 요청, 마지막 답변)] ----------
def text_of(c):
    if isinstance(c, str): return c
    return '\n'.join(x.get('text', '') for x in c or [] if isinstance(x, dict) and x.get('type') == 'text')

def rows(path):
    with open(path, encoding='utf-8', errors='replace') as f:
        for l in f:
            try: yield json.loads(l)
            except ValueError: pass  # 쓰는 중이라 잘린 줄

def ask_text(s):
    s = re.sub(r'<(system-reminder|ide_\w+|local-command-\w+|task-notification)\b.*?</\1[^>]*>', '', s, flags=re.S)
    cmd = re.search(r'<command-name>/?([^<]+)</command-name>', s)
    if cmd:
        args = re.search(r'<command-args>(.*?)</command-args>', s, re.S)
        return cmd[1].strip(), (args[1].strip() if args else '')
    return '', s.strip()

def read_claude(path):
    turns, cur, sdk = [], None, False
    for o in rows(path):
        sdk = sdk or str(o.get('entrypoint', '')).startswith('sdk')
        if o.get('isSidechain') or o.get('isMeta') or o.get('isCompactSummary'): continue
        s = text_of((o.get('message') or {}).get('content')) if isinstance(o.get('message'), dict) else ''
        if not s.strip(): continue
        if o.get('type') == 'user':
            cmd, ask = ask_text(s)
            if cmd.split(':')[-1] in ('sss', 'sss-local'):  # 직접 저장한 구간은 다시 저장하지 않는다
                turns = [t[:3] + [''] for t in turns]; cur = None; continue
            if not ask or ask.startswith(('<', '[Request interrupted')): continue
            cur = [o.get('uuid'), o.get('timestamp', ''), ask, '']; turns.append(cur)
        elif o.get('type') == 'assistant' and cur:
            cur[3] = s
    return [] if sdk else turns

def read_agy(path):
    turns, cur, sid = [], None, path.replace('\\', '/').split('/brain/')[1].split('/')[0]
    for o in rows(path):
        s = o.get('content') or ''
        if o.get('type') == 'USER_INPUT':
            m = re.search(r'<USER_REQUEST>(.*?)</USER_REQUEST>', s, re.S)
            ask = (m[1] if m else s).strip()
            if ask.startswith('/sss'):
                turns = [t[:3] + [''] for t in turns]; cur = None; continue
            cur = [f'{sid}:{o.get("step_index")}', o.get('created_at', ''), ask, '']; turns.append(cur)
        elif o.get('type') == 'PLANNER_RESPONSE' and s and cur:
            cur[3] = s
    return turns

SOURCES = [
    ('claude-code', HOME + '/.claude/projects/*/*.jsonl', read_claude, lambda p: os.path.basename(p)[:8]),
    ('antigravity', HOME + '/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl', read_agy,
     lambda p: p.replace('\\', '/').split('/brain/')[1][:8]),
]

# ---------- Google Takeout: '내 활동 > Gemini 앱' JSON이 든 zip ----------
TAKEOUT = os.environ.get('BRAIN_TAKEOUT') or os.path.dirname(B) + '/Takeout'
NO_TAKEOUT = HERE + '/no-takeout'  # 이 빈 파일이 있으면 가져오지 않는다. 같은 Drive를 쓰는 PC가 여러 대면 한 대만 가져와야 중복이 없다
problems = []
SKIP = ('라이브 프롬프트', '<Automated', 'Live Prompt', '[AI 브레인 자동 저장]')

def plain(h):
    h = re.sub(r'(?i)<br\s*/?>|</(p|li|h\d|tr|div|pre)>', '\n', h)
    return re.sub(r'\n\s*\n+', '\n', html.unescape(re.sub(r'<[^>]+>', ' ', h))).strip()

def read_takeout(path):  # {대화: [[id, 시각, 요청, 답변]]}
    items = []
    with zipfile.ZipFile(path) as z:
        if all(n.endswith('archive_browser.html') for n in z.namelist()): return None  # 목차만 든 파일
        for n in z.namelist():
            if n.endswith('.json'):
                d = json.loads(z.read(n).decode('utf-8-sig'))
                items += [x for x in d if isinstance(x, dict) and 'Gemini' in str(x.get('header', ''))] if isinstance(d, list) else []
    chats, last, cur = collections.defaultdict(list), None, ''
    for x in sorted(items, key=lambda x: x['time']):
        ask = re.sub(r'^Prompted\s+|\s*항목을 검색함$', '', x.get('title', '').strip())
        parts = [plain(h.get('html', '')) for h in x.get('safeHtmlItem') or []]; ans = '\n'.join(parts)
        t = datetime.datetime.fromisoformat(x['time'].replace('Z', '+00:00'))
        if last is None or (t - last).total_seconds() > IDLE: cur = f'{t:%m%d%H%M}'  # 링크가 없으면 30분 간격으로 대화를 나눈다
        last = t
        # 같은 문장을 여러 채팅에 보내면 Takeout이 링크 여러 개가 달린 항목 하나로 합친다
        ids = list(dict.fromkeys(m[:8] for m in re.findall(r'gemini\.google\.com/(?:u/\d+/)?app/(\w+)', json.dumps(x.get('details') or x.get('titleUrl') or '')))) or [cur]
        if re.search(r'^\s*[@/]sss\b|[@/]sss\s*$', ask) or (re.search(r'[@/]sss\b', ask) and 'MEM_' in ans):
            for i in ids: chats[i] = [t[:3] + [''] for t in chats[i]]  # 직접 저장한 구간
            continue
        if ask.startswith(SKIP): continue
        for n, i in enumerate(ids):
            a = parts[n] if len(parts) == len(ids) else ans if n == 0 else ''
            if a: chats[i].append([f'gemini:{i}:{x["time"]}', x['time'], ask, a])
    return chats

def cut(s, n):  # 앞(결론)과 끝(다음 할 일)을 남긴다
    return s if len(s) <= n else s[:n * 2 // 3] + '\n…(중략)…\n' + s[-n // 3:]

def day(t): return (t - datetime.timedelta(hours=4)).date()  # 하루는 새벽 4시에 바뀐다. 화요일 5시 정제가 읽을 파일을 그 전에 닫아 둔다

def today_file(src, sid, now):  # 이 대화를 오늘 이미 저장한 파일. 정제가 archive로 가져간 파일에는 덧붙이지 않는다
    for p in sorted(glob.glob(f'{B}/inbox/MEM_*-auto-{sid}.md'), reverse=True):
        key = os.path.basename(p)[4:-3]
        t = datetime.datetime.strptime(key[:13], '%Y%m%d-%H%M').replace(tzinfo=KST)
        if t.hour in (4, 5): continue  # 정제가 읽는 중일 수 있어 덧붙이지 않는다
        if day(t) == day(datetime.datetime.fromtimestamp(now, KST)) and not glob.glob(f'{B}/archive/{key}.*') and read(p).startswith(f'v:1|source:{src}|'): return p

def write(turns, src, sid, mt, now):
    new = [t for t in turns if t[3]]
    if not new: return []
    dest = today_file(src, sid, now)
    if not dest and sum(len(t[3]) for t in new) < MIN_ANSWER: return []
    ts = turns[-1][1]  # 파일 시각은 동기화·백업 때 한꺼번에 바뀐 적이 있어 대화 안의 시각을 쓴다
    end = datetime.datetime.fromisoformat(ts.replace('Z', '+00:00')).astimezone(KST) if ts else datetime.datetime.fromtimestamp(mt, KST)
    key = f'{end:%Y%m%d-%H%M}-auto-{sid}'
    out = [] if dest else [f'v:1|source:{src}|key:{key}|date:{end:%Y-%m-%d}']
    first = len(re.findall(r'^## \d+\. .*\n요청: ', read(dest), re.M)) + 1 if dest else 1
    pw = passwords('\n'.join(t[2] + '\n' + t[3] for t in new))
    for i, (_, _, ask, ans) in enumerate(new, first):
        ask, ans = clean(ask, pw), clean(ans, pw)  # 자르기 전에 지워야 잘린 키가 남지 않는다
        out += [f'## {i}. {" ".join(ask.split())[:40]}', '요청: ' + cut(ask, ASK_MAX), '결과: ' + cut(ans, ANSWER_MAX)]
    mode, dest = ('a', dest) if dest else ('w', f'{B}/inbox/MEM_{key}.md')
    with open(dest, mode, encoding='utf-8', newline='\n') as f: f.write('\n'.join(out) + '\n')
    return [dest]

def capture(now=None):
    now = now or time.time()
    st = load(STATE, {'files': {}, 'seen': []})
    seen, wrote = set(st['seen']), []
    paths = [(os.path.getmtime(p), p, src, rd, sid) for src, g, rd, sid in SOURCES for p in glob.glob(g)]
    for mt, p, src, rd, sid in sorted(paths, key=lambda x: x[0]):
        if now - mt < IDLE or st['files'].get(p) == mt: continue
        turns = [t for t in rd(p) if t[0] not in seen and (not t[1] or t[1] >= SINCE)]   # 포크·이어하기가 복사한 옛 대화는 여기서 빠진다
        wrote += write(turns, src, sid(p), mt, now)
        seen.update(t[0] for t in turns); st['files'][p] = mt; st['seen'] = sorted(seen)
        save(STATE, st)  # 파일마다 기록해야 중간에 끊겨도 두 번 저장하지 않는다
    for p in [] if os.path.exists(NO_TAKEOUT) else glob.glob(TAKEOUT + '/*.zip'):
        mt = os.path.getmtime(p)
        if st['files'].get(p) == mt: continue
        try: chats = read_takeout(p)
        except Exception as e:  # 받는 중이거나 형식이 바뀐 파일이 다른 저장까지 막지 않게 한다
            problems.append(f'{os.path.basename(p)}: {type(e).__name__} {e}'); continue
        if chats == {}: problems.append(f'{os.path.basename(p)}: Gemini JSON 없음')
        for sid, turns in (chats or {}).items():
            turns = [t for t in turns if t[0] not in seen and 'gemini:' + t[1] not in seen and t[1] >= SINCE]  # 뒤쪽은 v1.3.0까지 쓰던 번호
            if turns: wrote += write(turns, 'gemini-app', sid, mt, now)
            seen.update(t[0] for t in turns); st['seen'] = sorted(seen); save(STATE, st)
        st['files'][p] = mt; save(STATE, st)
    return wrote

# ---------- 찾기 ----------
# 어느 질문에나 나오는 말. 이 말이 겹쳤다고 같은 주제는 아니다
COMMON = re.compile('질문|문의|요청|확인|추천|가능|방법|알려|해줘|하는|있는|없는|어떻게|무엇|인지|진행|작업|수정|생성|분석|비교|검토|설명|내용|관련|현재|이전|다시|지금|이거|그거|그리고|근데|그런데|혹시|그럼|제가|내가|너가|네가')

def tok(s):
    s = s.lower(); out = re.findall(r'[a-z][a-z0-9]+|\d{3,}', s)
    for w in re.findall(r'[가-힣]+', s): out += [w[i:i + 2] for i in range(len(w) - 1)]
    return out

def read(p):
    with open(p, encoding='utf-8', errors='replace') as f: return f.read()

def episodes(s):  # [(요청, 결과)]. 형식이 다른 파일은 통째로 하나
    eps = [(' '.join(m[1].split()), m[2].strip()) for m in re.finditer(r'^요청: (.*?)\n(?:수행: .*?\n)?결과: (.*?)(?=^## \d+\. .*\n요청: |\Z)', s, re.M | re.S)]
    return eps or [('', s.partition('\n')[2].strip() if s.startswith('v:1|') else s.strip())]

def build_old(limit):  # 정제가 끝난 원문의 색인. archive는 바뀌지 않으므로 새 파일만 읽는다. 본문은 담지 않고 찾은 뒤에 다시 읽는다
    had = load(OLD, {}); names = {os.path.basename(p) for p in glob.glob(B + '/archive/*') if p.endswith(('.md', '.txt'))}; t = time.time()
    if not names: return  # 드라이브가 덜 붙은 상태면 기존 색인을 지킨다
    new = {n: had[n] for n in names & had.keys()}; left = sorted(names - had.keys(), reverse=True)
    for n in left:
        if time.time() - t > limit: break
        s = read(f'{B}/archive/{n}'); date = re.search(r'date:([\d-]+)', s[:200])
        new[n] = [date[1] if date else '', [[ask[:60], collections.Counter(tok((ask + ' ') * 2 + ans))] for ask, ans in episodes(s)]]
    if left or len(new) != len(had): save(OLD, new)

def build():
    docs = []
    for p in glob.glob(B + '/mem/*.md'):
        s = read(p); head, _, log = s.partition('# LOG')
        front, _, state = head.partition('# STATE')
        al = re.search(r'^aliases: \[(.*)\]', front, re.M); up = re.search(r'^updated: (.+)', front, re.M)
        c = collections.Counter(tok(head + log + (' ' + al[1] if al else '')))
        for w in tok((al[1] if al else '') + ' ' + os.path.basename(p)[:-3].replace('-', ' ')): c[w] += 3  # 별칭과 주제 이름은 본문의 말보다 주제를 잘 가리킨다
        docs.append([os.path.basename(p)[:-3], up[1].strip() if up else '', state.strip(), [l for l in log.splitlines() if l.strip()], c,
                     [a.strip().lower() for a in al[1].split(',') if len(a.strip()) >= 3] if al else []])
    if docs: save(INDEX, docs)  # 드라이브가 덜 붙은 상태면 기존 색인을 지킨다
    done = {os.path.basename(p).split('.')[0] for p in glob.glob(B + '/archive/*')}; new = []
    for p in glob.glob(B + '/inbox/MEM_*.md'):  # 아직 정제되지 않은 최근 대화. 요청 하나가 문서 하나
        key = os.path.basename(p)[4:-3]
        if key in done: continue
        s = read(p); date = re.search(r'date:([\d-]+)', s[:200])
        for ask, ans in episodes(s):
            if len(ans) >= 120: new.append([key, date[1] if date else '', ask[:200] + '\n' + ans[:4000], [], collections.Counter(tok((ask + ' ') * 2 + ans[:4000])), []])
    if os.path.isdir(B + '/inbox'): save(RECENT, new)

def rank(q, docs, pool=None):  # pool: 드문 말인지 잴 때 쓰는 전체 기록. 최근 대화가 몇 개뿐이어도 점수가 무너지지 않는다
    if not docs: return []
    qs = set(tok(COMMON.sub(' ', q))); n = len(docs); pool = pool or docs; N = len(pool); L = [sum(d[4].values()) for d in docs]; av = (sum(L) / n) or 1; sc = [0.0] * n
    for x in qs:
        hit = [i for i in range(n) if x in docs[i][4]]
        if not hit: continue
        df = sum(x in d[4] for d in pool); idf = math.log(1 + (N - df + .5) / (df + .5))
        for i in hit:
            f = docs[i][4][x]; sc[i] += idf * f * 2.2 / (f + 1.2 * (.25 + .75 * L[i] / av))
    ql = q.lower()
    for i, d in enumerate(docs):
        if any(a in ql for a in d[5]): sc[i] += ALIAS
    return sorted(((s, i) for i, s in enumerate(sc)), reverse=True)

def sure(q, d, docs, need=.5):  # 질문에 나온 드문 말의 절반(need) 이상이 이 기록에 있거나, 별칭이 그대로 나왔다
    if any(a in q.lower() for a in d[5]): return True
    w = {x: math.log(1 + len(docs) / (1 + sum(x in o[4] for o in docs))) for x in set(tok(COMMON.sub(' ', q)))}
    return sum(v for x, v in w.items() if x in d[4]) >= need * sum(w.values()) > 0

def lines_for(q, d, n, need=2):
    qs = set(tok(COMMON.sub(' ', q)))
    return ['- ' + l[:300] for h, l in sorted(((len(qs & set(tok(l))), l) for l in d[3]), reverse=True)[:n] if h >= need]

def spot(q, s, n=600):  # 긴 답변에서 질문의 말이 가장 많이 모인 n자
    if len(s) <= n: return s
    qs = set(tok(COMMON.sub(' ', q))); starts = [0] + [m.end() for m in re.finditer(r'\n|[.!?] ', s) if m.end() < len(s) - 40]
    hits = [len(qs & set(tok(s[i:i + n]))) for i in starts]; same = [i for i, h in zip(starts, hits) if h == max(hits)]
    i = same[len(same) // 2] if max(hits) else 0; return ('…' if i else '') + s[i:i + n]  # 같은 곳이 여럿이면 가운데. 맨 앞을 고르면 찾던 말 바로 뒤의 답이 잘린다

def gist(d):  # 상태의 첫 문장 하나
    return next((l.strip(' -*#')[:160] for l in d[2].splitlines() if len(l) > 15), '')

def find(q):  # /hhh가 한 번에 쓰는 검색: 주제의 현재 결론, 맞는 기록 줄, 아직 정리되지 않은 최근 대화
    if not os.path.isdir(B + '/mem') and not load(INDEX, []): return '기억 저장소에 접근할 수 없음'
    try:
        if os.path.isdir(B + '/mem'): build(); build_old(2)
    except OSError: pass  # 색인을 새로 못 만들면 있던 색인으로 찾는다
    docs, new, out = load(INDEX, []), load(RECENT, []), []
    past = [[n.split('.')[0], date, [n, i, ask], [], c, []] for n, (date, eps) in load(OLD, {}).items() for i, (ask, c) in enumerate(eps)]; every = docs + new + past
    span = re.search(r'(\d{4}-\d\d(?:-\d\d)?)(?:~(\d{4}-\d\d(?:-\d\d)?))?', q)
    if span:  # 날짜나 기간이 있으면 그때의 대화만 본다
        q = q.replace(span[0], ' '); new, past = ([d for d in x if span[1] <= d[1] <= (span[2] or span[1]) + '~'] for x in (new, past))
        if not tok(COMMON.sub(' ', q)):
            days = sorted({d[0]: f'- {d[1]} <{d[0]}> {d[2][2] if isinstance(d[2], list) else d[2].partition(chr(10))[0][:60]}' for d in reversed(new + past)}.values())
            return f'{span[0]} 대화 {len(days)}개\n' + '\n'.join(days[-40:]) if days else f'기록 없음: {span[0]}'
    try:
        st = read(B + '/_status.md'); run = re.search(r'run:([\d-]+)', st)
        old = (datetime.date.today() - datetime.date.fromisoformat(run[1])).days if run else 99
        if old > 8 or 'result:error' in st: out.append(f'주의: 마지막 정리가 {old}일 전이거나 실패했다. 아래 "최근 대화"를 우선한다.')
    except (OSError, ValueError): pass
    r = [(s, docs[i]) for s, i in rank(q, docs) if s > 0]
    good = [x for k, x in enumerate(r[:3]) if x[0] >= max(r[0][0] * .6, 5) and (k == 0 or sure(q, x[1], docs) or x[0] >= r[0][0] * SECOND)]
    late = []  # 질문의 드문 말이 별로 없는 주제는 짧게, 최근 대화 뒤에 둔다
    for k, (s, d) in enumerate(good):
        if not sure(q, d, docs): late.append(f'[[{d[0]}]] (기준일 {d[1]}, 관련이 약할 수 있음)\n{d[2][:500]}\n' + '\n'.join(lines_for(q, d, 2)))
        else: out.append(f'[[{d[0]}]] (기준일 {d[1]})\n{d[2][:2500 if k == 0 else 1000]}\n' + '\n'.join(lines_for(q, d, 8 if k == 0 else 3, 0 if k == 0 else 2)))
    seen = set()
    for s, i in rank(q, new, every)[:12] if new else []:
        d = new[i]
        if s < 8 or len(seen) == 3: break
        if d[0] in seen: continue
        seen.add(d[0]); ask, _, ans = d[2].partition('\n')
        out.append(f'최근 대화(정리 전) <{d[0]}> {d[1]}\n요청: {ask}\n결과: {spot(q, ans)}')
    shown = 0
    for s, i in rank(q, past, every)[:12]:  # 정제는 대화마다 몇 줄만 남긴다. 그 밖의 세부 사항은 원문에서 찾는다
        key, date, (n, k, _) = past[i][:3]
        if s < 5 or shown == 2: break
        if key in seen: continue
        try: ask, ans = episodes(read(f'{B}/archive/{n}'))[k]
        except (OSError, IndexError): continue
        shown += 1
        out.append(f'지난 대화 원문 <{key}> {date}\n요청: {ask[:200]}\n결과: {spot(q, ans)}')
    out += late
    rest = [f'{d[0]}: {gist(d)[:80]}' for s, d in r[len(good):len(good) + 5] if s >= r[0][0] * .4] if r else []
    if rest: out.append('다른 후보 주제(필요하면 이름으로 다시 찾기)\n- ' + '\n- '.join(rest))
    if not good and not seen and not shown: return '\n\n'.join(['기록 없음'] + out)
    return '\n\n'.join(out) + f'\n\n더 볼 곳: 주제 전체 {B}/mem/<주제>.md, 원문 {B}/archive/<키>.*, 최근 대화 {B}/inbox/MEM_<키>.md, 취향·조건 {B}/me.md'

# ---------- 새 버전 알림 (끄기: 환경 변수 NO_UPDATE_NOTIFIER=1) ----------
def look(now=None):  # sync가 하루 한 번 GitHub에 버전 번호만 묻는다. 실패해도 저장에는 영향이 없다
    now = now or time.time()
    try:
        u = load(UPDATE, {})
        if os.environ.get('NO_UPDATE_NOTIFIER') or 0 <= now - u.get('at', 0) < 86400: return
        u['tag'] = json.loads(fetch(f'https://api.github.com/repos/{REPO}/releases/latest'))['tag_name']
        u['at'] = now; save(UPDATE, u)  # 성공했을 때만 적는다. 인터넷이 없었으면 다음 sync가 다시 묻는다
    except Exception: pass

def fetch(url):
    with urllib.request.urlopen(url, timeout=8) as r: return r.read()

def news(today):  # 새 버전이 있으면 하루 한 번, /hhh 결과에 덧붙일 한 줄
    u = load(UPDATE, {}); tag = u.get('tag', '')
    if os.environ.get('NO_UPDATE_NOTIFIER') or u.get('told') == today or not re.fullmatch(r'v\d{1,4}\.\d{1,4}\.\d{1,4}', tag): return ''
    if tuple(map(int, tag[1:].split('.'))) <= tuple(map(int, VERSION.split('.'))): return ''
    u['told'] = today; save(UPDATE, u)
    return (f'[ai-brain] 새 버전 {tag}이 나왔다(지금 v{VERSION}). 질문에 답한 뒤 사용자에게 한 줄로 알려 준다: 바뀐 점은 https://github.com/{REPO}/releases/latest , '
            '받으려면 설치할 때 쓴 폴더를 Claude Code로 열고 "UPDATE.md 읽고 업데이트해줘"라고 입력. 사용자가 시키기 전에는 업데이트하지 않는다.')

def load(p, default):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except FileNotFoundError: return default

def save(p, o):
    t = f'{p}.{os.getpid()}.tmp'  # 두 창이 동시에 저장해도 서로의 임시 파일을 건드리지 않는다
    with open(t, 'w', encoding='utf-8') as f: json.dump(o, f, ensure_ascii=False)
    for i in range(5):  # 다른 창이 같은 순간에 읽고 있으면 윈도우는 잠깐 거부한다
        try: return os.replace(t, p)
        except PermissionError:
            if i == 4:
                try: os.unlink(t)
                except OSError: pass
                raise
            time.sleep(.1)

if __name__ == '__main__':
    if sys.argv[1] == 'find':  # 없앤 recall을 부르는 옛 훅이 남아 있어도 아무것도 하지 않고 끝난다
        sys.stdout.reconfigure(encoding='utf-8'); print(find(' '.join(sys.argv[2:])))
        line = news(f'{datetime.date.today()}')
        if line: print('\n' + line)
    elif sys.argv[1] == 'sync':
        look()
        try:
            if os.path.isdir(B + '/inbox'): capture(); build(); build_old(600)
            msg = ('Takeout 문제 ' + ' / '.join(problems) if problems else 'ok') if os.path.isdir(B + '/inbox') else 'Drive 폴더 없음'
        except Exception as e: msg = f'error {type(e).__name__}: {e}'
        with open(HERE + '/last_run.txt', 'w', encoding='utf-8') as f: f.write(f'{datetime.datetime.now():%Y-%m-%d %H:%M} {msg}\n')
