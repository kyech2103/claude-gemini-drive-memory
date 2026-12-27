"""python test_brain.py : 임시 폴더에서 저장·중복 제거·비밀 제거·회상을 확인한다"""
import glob, json, os, sys, tempfile, time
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
for x in ('900101-1234567', '1234-5678-9012-3456', '계좌 110-123-456789', '서울시 중구 세종대로 110', 'AIza' + 'a' * 35, '비밀번호 `48201957`로 연결', '비밀번호가 `48201957`**로 바뀜', 'password=hunter22'): assert '삭제]' in brain.clean(x), x
assert brain.clean('토큰 사용량은 1234개, 버전 2026-12-22') == '토큰 사용량은 1234개, 버전 2026-12-22'
assert brain.clean('비밀번호 8자 이상, 토큰 12000개') == '비밀번호 8자 이상, 토큰 12000개'
x = '비밀번호 `48201957`로 연결. 칸에는 기본값 `48201957`이 있음'; assert '48201957' not in brain.clean(x, brain.passwords(x))
docs = [[f't{i}', '', '결론', ['로그'], {'공통': 30}, []] for i in range(20)] + [['life-doorlock', '2026-12-01', '게이트맨 선택', [], {k: 3 for k in brain.tok('현관 디지털 도어락 게이트맨')}, ['도어락']]]
brain.save(brain.INDEX, docs)
assert brain.recall('현관 디지털 도어락 뭐 샀더라')[1] == ['life-doorlock'] and not brain.recall('고마워 이제 됐어')[0]
assert not brain.recall('현관 디지털 도어락 뭐 샀더라', ['life-doorlock'])[0]
def item(time, title, ans, url='abc12345ff'): return {'header': 'Gemini 앱', 'title': title, 'time': time, 'titleUrl': 'https://gemini.google.com/app/' + url, 'safeHtmlItem': [{'html': f'<p>{ans}</p>'}]}
def tz(name, *items):
    with zipfile.ZipFile(f'{T}/tk/{name}.zip', 'w') as z: z.writestr('Takeout/내 활동/Gemini 앱/내활동.json', json.dumps(items))
i1 = item('2026-12-21T01:00:00.1Z', '깡통차 추천 항목을 검색함', '아반떼 &amp; K4 ' + LONG); i2 = item('2026-12-21T01:05:00.1Z', '@sss 항목을 검색함', LONG)
i3 = item('2026-12-22T01:00:00.1Z', '보험료는? 항목을 검색함', '90만원 ' + LONG); i4 = item('2026-12-22T02:00:00.1Z', '라이브 프롬프트 <Automated', LONG, 'zzz')
tz('a', i2, i1); assert brain.capture() == []                                    # @sss로 저장한 챗은 제외
tz('b', i4, i3, i2, i1); k = brain.capture(); assert len(k) == 1 and '보험료' in brain.read(k[0]) and '아반떼' not in brain.read(k[0]), k
tz('c', i4, i3, i2, i1); assert brain.capture() == []                            # 매번 전체 기록이 와도 새 것만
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
t, n = brain.recall('거실 커튼 레일 길이 얼마였지 커튼 브래킷 위치'); assert '3.2미터' in t and n == ['+20261220-0900-auto-abab1212'], (t, n)
assert not brain.recall('거실 커튼 레일 길이 얼마였지 커튼 브래킷 위치', me='abab1212-0000')[0]     # 지금 대화 자신은 다시 알려 주지 않는다
inbox('efef5678-1111-2222', '베란다 화분 물주기 간격 정하기', '베란다 화분은 일주일에 한 번 물을 주기로 했습니다. ' + '화분 흙 마름 상태를 확인했습니다. ' * 5)
brain.build()
assert not brain.recall('베란다 화분 물주기 간격 얼마였지 화분 흙 마름', me='efef5678-1111-2222')[0]  # /sss-local 수동 저장 키도 제외한다
docs = [[f't{i}', '', '결론', [], {'공통': 30}, []] for i in range(20)] + [['life-lock', '2026-12-01', '결론: 게이트맨 모델로 정했습니다.', [], {k: 9 for k in brain.tok('현관 디지털 도어락 게이트맨')}, []]]
brain.save(brain.INDEX, docs); t, n = brain.recall('현관 디지털 도어락 말고 자동차 타이어 공기압 겨울철 적정 수치 궁금해')
assert n in ([], ['?life-lock']) and len(t) < 500, (n, t)                          # 확신이 낮으면 전문을 넣지 않는다
mk = lambda n, words, f: [n, '2026-12-01', f'결론: {n} 결론입니다. 자세한 내용은 기록에 있습니다.', [], {k: f for k in brain.tok(words)}, []]
brain.save(brain.INDEX, docs[:20] + [mk('door-a', '현관 디지털 도어락 건전지 교체', 9), mk('door-b', '현관 디지털 도어락 문의', 3)])
q = '현관 디지털 도어락 건전지 교체 언제 했지'; t, n = brain.recall(q)
assert n[0] == 'door-a' and '~door-b' in n and '다른 후보: [[door-b]]' in t and not any('t1' in x for x in n), (n, t)  # 둘째 이하는 이름만, 관계없는 주제는 빼고
assert not brain.recall(q, n)[0]                                                     # 한 번 알린 것은 되풀이하지 않는다
import shutil
for p in glob.glob(T + '/b/mem/*') + glob.glob(T + '/b/inbox/*') + glob.glob(T + '/b/archive/*'): os.remove(p)
for i in range(10): inbox(f'20261221-08{i:02d}-auto-0000{i:04d}', f'기타 잡담 {i}', f'다른 이야기 {i} 내용입니다. ' * 10)
inbox('20261221-0900-auto-9999aaaa', '주방 조명 색온도 고르기', '주방 조명은 주백색 4000K로 정했습니다. ' + '조명 밝기와 색온도를 비교했습니다. ' * 5)
brain.save(brain.INDEX, []); brain.save(brain.RECENT, [])
assert '4000K' in brain.find('주방 조명 색온도')                                    # mem/이 비어 있어도 RECENT를 갱신하고 ZeroDivisionError 없이 찾는다
for p in glob.glob(T + '/b/inbox/*'): os.remove(p)
# ---------- 한 대화는 하루 파일 하나 ----------
import datetime as D, glob, re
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
