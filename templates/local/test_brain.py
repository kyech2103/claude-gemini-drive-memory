"""python test_brain.py : 임시 폴더에서 저장·중복 제거·비밀 제거·찾기를 확인한다"""
import glob, json, os, subprocess, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ['BRAIN_STATE'] = T; os.environ['BRAIN_DIR'] = T + '/b'
for d in ('inbox', 'archive', 'mem'): os.makedirs(f'{T}/b/{d}')
os.environ['BRAIN_TAKEOUT'] = T + '/tk'; os.makedirs(T + '/tk')
import brain, zipfile
brain.SINCE = ''  # 예시 날짜가 저장 시작일보다 옛날이어도 시험할 수 있게 한다
P = T + '/p/x'; os.makedirs(P); brain.SOURCES = [('claude-code', T + '/p/*/*.jsonl', brain.read_claude, lambda p: os.path.basename(p)[:8])]
def w(n, *r, mode='w'):
    with open(f'{P}/{n}.jsonl', mode, encoding='utf-8') as f:
        for u, t, s in r: f.write(json.dumps({'uuid': u, 'type': t, 'timestamp': '', 'message': {'content': s}}) + '\n')
    os.utime(f'{P}/{n}.jsonl', (time.time() - 7200 + len(os.listdir(P)),) * 2)
LONG = '답변 ' * 100
w('aaaaaaaa', ('1', 'user', '도어락 추천해줘 비밀번호: abcd1234!'), ('2', 'assistant', '중간'), ('3', 'assistant', '게이트맨 ' + LONG + ' sk-ant-abcdefghijklmnop1234'))
a = brain.capture(); assert len(a) == 1
s = brain.read(a[0]); assert '게이트맨' in s and '중간' not in s and 'abcd1234' not in s and 'sk-ant' not in s, s[:300]
assert brain.capture() == []                                                    # 바뀐 게 없으면 저장 안 함
w('bbbbbbbb', ('1', 'user', '도어락 추천해줘'), ('3', 'assistant', LONG), ('4', 'user', '설치비는?'), ('5', 'assistant', '5만원 ' + LONG))
b = brain.capture(); assert len(b) == 1 and '게이트맨' not in brain.read(b[0]) and '설치비' in brain.read(b[0])   # 포크는 새 부분만
w('cccccccc', ('6', 'user', '저장된 질문'), ('7', 'assistant', LONG), ('8', 'user', '<command-name>/sss</command-name>'), ('9', 'assistant', LONG))
assert brain.capture() == []                                                    # /sss로 저장한 구간 제외
w('dddddddd', ('10', 'user', '진행 중'), ('11', 'assistant', LONG)); os.utime(P + '/dddddddd.jsonl')
assert brain.capture() == []                                                    # 아직 쓰는 중
for x in ('900101-1234567', '1234-5678-9012-3456', '계좌 110-123-456789', '서울시 중구 세종대로 110', 'AIza' + 'a' * 35, 'postgres://app:S3cretPw@db.example.com/x', 'redis://:p4ss@localhost', 'Authorization: Bearer ' + 'ab1' * 9, 'npm_' + 'a1' * 18, 'glpat-' + 'x' * 20, 'sk_' + 'live_' + 'a1b2' * 6, '비밀번호 `48201957`로 연결', '비밀번호가 `48201957`**로 바뀜', 'password=hunter22'): assert '삭제]' in brain.clean(x), x
assert brain.clean('토큰 사용량은 1234개, 버전 2026-12-22') == '토큰 사용량은 1234개, 버전 2026-12-22'
for x in ('https://example.com:8080/a@b', 'bearer token이 필요합니다', 'git@github.com:a/b.git', 'http://a.com:80 과 메일 b@c.com'): assert brain.clean(x) == x, x
assert brain.clean('비밀번호 8자 이상, 토큰 12000개') == '비밀번호 8자 이상, 토큰 12000개'
x = '비밀번호 `48201957`로 연결. 칸에는 기본값 `48201957`이 있음'; assert '48201957' not in brain.clean(x, brain.passwords(x))
def item(time, title, ans, url='abc12345ff'): return {'header': 'Gemini 앱', 'title': title, 'time': time, 'titleUrl': 'https://gemini.google.com/app/' + url, 'safeHtmlItem': [{'html': f'<p>{ans}</p>'}]}
def tz(name, *items):
    with zipfile.ZipFile(f'{T}/tk/{name}.zip', 'w') as z: z.writestr('Takeout/내 활동/Gemini 앱/내활동.json', json.dumps(items))
i1 = item('2026-12-21T01:00:00.1Z', '깡통차 추천 항목을 검색함', '아반떼 &amp; K4 ' + LONG); i2 = item('2026-12-21T01:05:00.1Z', '@sss 항목을 검색함', LONG)
i3 = item('2026-12-22T01:00:00.1Z', '보험료는? 항목을 검색함', '90만원 ' + LONG); i4 = item('2026-12-22T02:00:00.1Z', '라이브 프롬프트 <Automated', LONG, 'zzz')
tz('a', i2, i1); assert brain.capture() == []                                    # @sss로 저장한 챗은 제외
tz('b', i4, i3, i2, i1); k = brain.capture(); assert len(k) == 1 and '보험료' in brain.read(k[0]) and '아반떼' not in brain.read(k[0]), k
i5 = item('2026-12-23T01:00:00.1Z', '첫 챗 항목을 검색함', LONG, 'chat1111'); i6 = item('2026-12-23T01:01:00.1Z', '둘째 챗 항목을 검색함', LONG, 'chat2222')
i7 = item('2026-12-23T01:02:00.1Z', '좋네. @sss 항목을 검색함', ''); i7['details'] = [{'url': 'https://gemini.google.com/app/chat1111'}, {'url': 'https://gemini.google.com/app/chat2222?target=agent'}]
tz('d', i7, i6, i5); assert brain.capture() == []                                # 여러 채팅의 @sss가 한 항목으로 합쳐진 경우
tz('c', i4, i3, i2, i1); assert brain.capture() == []                            # 매번 전체 기록이 와도 새 것만
with zipfile.ZipFile(f'{T}/tk/toc.zip', 'w') as z: z.writestr('Takeout/archive_browser.html', '')
assert brain.capture() == [] and not brain.problems
i8 = item('2026-12-24T01:00:00.1Z', '옛 번호 항목을 검색함', LONG, 'chat3333'); i9 = item('2026-12-24T03:00:00.1Z', '꺼진 PC 항목을 검색함', LONG, 'chat4444')
st = brain.load(brain.STATE, {}); st['seen'].append('gemini:2026-12-24T01:00:00.1Z'); brain.save(brain.STATE, st)
tz('e', i8); assert brain.capture() == []                                        # v1.3.0까지의 번호로 저장한 대화도 다시 저장하지 않는다
open(brain.NO_TAKEOUT, 'w').close(); tz('f', i9); assert brain.capture() == []    # no-takeout 파일이 있는 PC는 가져오지 않는다
os.remove(brain.NO_TAKEOUT); assert len(brain.capture()) == 1                     # 지우면 그때 가져온다
open(f'{T}/tk/broken.zip', 'w').write('x'); assert brain.capture() == [] and brain.problems
asked = []; tag = ['v9.0.0']; os.environ.pop('NO_UPDATE_NOTIFIER', None)
def fake(url): asked.append(url); return json.dumps({'tag_name': tag[0]})
brain.fetch = fake; brain.look(); brain.look(); assert len(asked) == 1               # 하루 한 번만 묻는다
assert 'v9.0.0' in brain.news('d1') and not brain.news('d1') and brain.news('d2')  # 하루 한 번만 알린다
os.environ['NO_UPDATE_NOTIFIER'] = '1'; brain.look(time.time() + 90000); assert len(asked) == 1 and not brain.news('d3'); del os.environ['NO_UPDATE_NOTIFIER']
for i, t in enumerate(('v' + brain.VERSION, 'v0.0.1', 'v9.0.0 rm')): tag[0] = t; brain.look(time.time() + 90000 * (i + 1)); assert not brain.news('d4'), t
assert len(asked) == 4
def down(url): raise OSError
brain.fetch = down; brain.look(time.time() + 900000)                             # 인터넷이 없으면 조용히 지나가고, 다음에 다시 묻는다
tag[0] = 'v9.0.0'; brain.fetch = fake; brain.look(time.time() + 900900); assert len(asked) == 5 and brain.news('d5')
# ---------- 찾기: 정리된 주제 + 아직 정리 전인 대화 ----------
def mem(n, al, up, state, log=''): open(f'{T}/b/mem/{n}.md', 'w', encoding='utf-8').write(f'---\naliases: [{al}]\nupdated: {up}\n---\n# STATE\n{state}\n# LOG\n{log}\n')
for i in range(12): mem(f'etc-{i}', f'기타{i}번 주제', '2026-11-01', f'결론: 다른 이야기 {i} 공통으로 나오는 문장입니다.')
mem('life-doorlock', '도어락, 게이트맨', '2026-12-01', '결론: 현관 디지털 도어락은 게이트맨 모델로 결정했습니다.', '2026-12-01|20261201-0900-a1||현관 도어락 설치비 5만원, 현관 두께 확인')
def inbox(key, ask, ans): open(f'{T}/b/inbox/MEM_{key}.md', 'w', encoding='utf-8').write(f'v:1|source:claude-code|key:{key}|date:2026-12-20\n## 1. {ask[:40]}\n요청: {ask}\n결과: {ans}\n')
inbox('20261220-0900-auto-abab1212', '거실 커튼 레일 길이 정하기', '커튼 레일은 3.2미터로 주문했습니다. ' + '커튼 레일 길이와 브래킷 위치를 재었습니다. ' * 5)
inbox('20261219-0900-auto-cdcd3434', '욕실 선반 정하기', '이미 정제된 대화입니다. ' * 10); open(f'{T}/b/archive/20261219-0900-auto-cdcd3434.1.md', 'w').close()
open(f'{T}/b/_status.md', 'w', encoding='utf-8').write('v:1|run:2020-01-01T00:00:00Z|result:ok\n')
o = brain.find('현관 도어락 설치비'); assert '[[life-doorlock]]' in o and '5만원' in o and o.startswith('주의: 마지막 정리가') and '커튼' not in o, o
o = brain.find('거실 커튼 레일'); assert '3.2미터' in o and '20261220-0900-auto-abab1212' in o and '도어락' not in o, o
assert '이미 정제된' not in brain.find('욕실 선반'), brain.find('욕실 선반')
assert brain.find('zzzz').startswith('기록 없음')
def cli(*a): return subprocess.run([sys.executable, '-X', 'utf8', brain.__file__, *a], input='{"session_id":"s","prompt":"현관 도어락 설치비 얼마였지"}', capture_output=True, text=True, encoding='utf-8')
r = cli('recall'); assert (r.returncode, r.stdout, r.stderr) == (0, '', '') and not os.path.exists(T + '/used'), r   # 옛 훅이 남아 있어도 기억을 넣지 않는다
brain.save(brain.UPDATE, {'tag': 'v9.0.0', 'at': time.time()})
o = cli('find', '현관 도어락 설치비').stdout; assert '5만원' in o and 'v9.0.0' in o, o                             # 새 버전은 /hhh 결과 끝에 하루 한 번만
o = cli('find', '현관 도어락 설치비').stdout; assert '5만원' in o and 'v9.0.0' not in o, o
import shutil
for p in glob.glob(T + '/b/mem/*') + glob.glob(T + '/b/inbox/*') + glob.glob(T + '/b/archive/*'): os.remove(p)
for i in range(10): inbox(f'20261221-08{i:02d}-auto-0000{i:04d}', f'기타 잡담 {i}', f'다른 이야기 {i} 내용입니다. ' * 10)
inbox('20261221-0900-auto-9999aaaa', '주방 조명 색온도 고르기', '주방 조명은 주백색 4000K로 정했습니다. ' + '조명 밝기와 색온도를 비교했습니다. ' * 5)
brain.save(brain.INDEX, []); brain.save(brain.RECENT, [])
assert '4000K' in brain.find('주방 조명 색온도')                                    # mem/이 비어 있어도 RECENT를 갱신하고 ZeroDivisionError 없이 찾는다
for p in glob.glob(T + '/b/inbox/*'): os.remove(p)
# ---------- 한 대화는 하루 파일 하나 ----------
import datetime as D, glob, re
# ---------- 정제가 끝난 원문 ----------
for p in glob.glob(T + '/b/archive/*'): os.remove(p)
def old(key, date, *eps): open(f'{T}/b/archive/{key}.20270101000000.md', 'w', encoding='utf-8').write(f'v:1|source:claude-code|key:{key}|date:{date}\n' + ''.join(f'## {i}. {a[:40]}\n요청: {a}\n결과: {b}\n' for i, (a, b) in enumerate(eps, 1)))
for i in range(12): old(f'20261101-08{i:02d}-auto-1111{i:04d}', '2026-11-01', (f'기타 잡담 {i}', f'다른 이야기 {i} 내용입니다. ' * 10))
old('20261210-0900-auto-7777bbbb', '2026-12-10', ('욕실 환풍기 고르기', '환풍기 종류를 견주었습니다. ' * 60 + '환풍기 타공 지름은 150mm입니다. ' + '그 밖의 설명입니다. ' * 60), ('욕실 환풍기 배선', '환풍기 배선은 2.5SQ 전선을 씁니다. ' * 3))
o = brain.find('욕실 환풍기 타공 지름'); assert '150mm' in o and '2.5SQ' in o and '20261210-0900-auto-7777bbbb' in o and not o.startswith('기록 없음') and len(o) < 2500, o   # 긴 답변에서는 맞는 대목을, 같은 대화의 다른 대목도 보여 준다
o = brain.find('2026-12-05~2026-12'); assert '대화 1개' in o and '욕실 환풍기 고르기' in o, o                       # 기간만 있으면 그때의 대화 목록
assert '150mm' in brain.find('2026-12-10 환풍기 타공') and '150mm' not in brain.find('2026-11 환풍기 타공') and brain.find('2020-01').startswith('기록 없음')
n = []; real = brain.read; brain.read = lambda p: n.append(p) or real(p); brain.build_old(9); brain.read = real; assert not n   # 한 번 읽은 원문은 다시 읽지 않는다
os.remove(glob.glob(T + '/b/archive/20261210*')[0]); assert '150mm' not in brain.find('욕실 환풍기 타공 지름')        # 지운 원문은 색인에서도 빠진다
P = T + '/day/x'; os.makedirs(P); brain.SOURCES = [('claude-code', T + '/day/*/*.jsonl', brain.read_claude, lambda p: os.path.basename(p)[:8])]   # 위 시험의 대화와 섞이지 않게 한다
def at(s): return D.datetime.strptime(s, '%Y-%m-%d %H:%M').replace(tzinfo=brain.KST)
def talk(sid, n, when, ans=None, folder=P):
    t = at(when); u = t.astimezone(D.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'); f = f'{folder}/{sid}.jsonl'
    with open(f, 'a', encoding='utf-8') as o:
        for k, s in (('user', f'질문{n}번'), ('assistant', ans or f'답변{n}번 ' + LONG)): o.write(json.dumps({'uuid': f'{sid}{n}{k}', 'type': k, 'timestamp': u, 'message': {'content': s}}) + '\n')
    os.utime(f, (t.timestamp(),) * 2)
def cap(when): return [os.path.basename(p) for p in brain.capture(at(when).timestamp())]
def files(sid): return sorted(os.path.basename(p) for p in glob.glob(f'{T}/b/inbox/*-auto-{sid}.md'))
def body(f): return brain.read(f'{T}/b/inbox/{f}')
def heads(f): return re.findall(r'^## (\d+)\. 질문(\d+)번', body(f), re.M)

A = 'MEM_20270104-1400-auto-e1e1e1e1.md'                                         # 2027-01-04는 월요일
talk('e1e1e1e1', 1, '2027-01-04 14:00', '## 1. 답변 안의 제목\n' + LONG); assert cap('2027-01-04 14:10') == [] and cap('2027-01-04 14:31') == [A]
talk('e1e1e1e1', 2, '2027-01-04 18:00'); assert cap('2027-01-04 18:31') == [A]   # 쉬었다 이어 해도 같은 파일
talk('e1e1e1e1', 3, '2027-01-04 19:30', '짧은 답'); assert cap('2027-01-04 20:01') == [A] and '짧은 답' in body(A)
talk('e1e1e1e1', 4, '2027-01-05 02:30'); assert cap('2027-01-05 03:01') == [A]   # 자정을 넘겨도 같은 파일
assert heads(A) == [(str(i), str(i)) for i in (1, 2, 3, 4)] and body(A).count('v:1|') == 1 and cap('2027-01-05 03:16') == []
done = body(A); talk('e1e1e1e1', 5, '2027-01-05 03:40'); k = cap('2027-01-05 04:15')
assert k == ['MEM_20270105-0340-auto-e1e1e1e1.md'] and body(A) == done                  # 4시가 지나면 어제 파일은 그대로
talk('e1e1e1e1', 6, '2027-01-05 04:20'); k = cap('2027-01-05 04:51'); assert k == ['MEM_20270105-0420-auto-e1e1e1e1.md']
talk('e1e1e1e1', 7, '2027-01-05 04:55'); k = cap('2027-01-05 05:26'); assert k == ['MEM_20270105-0455-auto-e1e1e1e1.md']   # 정제 시간대 파일에는 덧붙이지 않는다
talk('e1e1e1e1', 8, '2027-01-05 10:00'); talk('e1e1e1e1', 9, '2027-01-05 11:00'); assert cap('2027-01-05 11:31') == ['MEM_20270105-1100-auto-e1e1e1e1.md']
talk('e1e1e1e1', 10, '2027-01-05 13:00'); assert cap('2027-01-05 13:31') == ['MEM_20270105-1100-auto-e1e1e1e1.md']
every = ''.join(body(f) for f in files('e1e1e1e1')); assert [every.count(f'요청: 질문{i}번\n') for i in range(1, 11)] == [1] * 10   # 빠짐도 겹침도 없다

talk('f2f2f2f2', 1, '2027-01-06 21:00'); assert cap('2027-01-06 21:31') == ['MEM_20270106-2100-auto-f2f2f2f2.md']
talk('f2f2f2f2', 2, '2027-01-06 23:50'); assert cap('2027-01-07 19:00') == ['MEM_20270106-2350-auto-f2f2f2f2.md']   # 바로 껐다가 다음 날 켠 경우
talk('f2f2f2f2', 3, '2027-01-07 19:10'); assert cap('2027-01-07 19:41') == ['MEM_20270107-1910-auto-f2f2f2f2.md']
open(f'{T}/b/archive/20270107-1910-auto-f2f2f2f2.20270107104100.md', 'w').close()
talk('f2f2f2f2', 4, '2027-01-07 21:00'); assert cap('2027-01-07 21:31') == ['MEM_20270107-2100-auto-f2f2f2f2.md']   # 이미 정제된 파일에는 덧붙이지 않는다
P2 = T + '/q/x'; os.makedirs(P2); brain.SOURCES.append(('antigravity', T + '/q/*/*.jsonl', brain.read_claude, lambda p: os.path.basename(p)[:8]))
talk('f2f2f2f2', 5, '2027-01-07 22:00', folder=P2); k = cap('2027-01-07 22:31'); assert k == ['MEM_20270107-2200-auto-f2f2f2f2.md'] and 'antigravity' in body(k[0])
print('OK')
