"""python test_brain.py : 임시 폴더에서 저장·중복 제거·비밀 제거·회상을 확인한다"""
import json, os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ['BRAIN_STATE'] = T; os.environ['BRAIN_DIR'] = T + '/b'
for d in ('inbox', 'archive', 'mem'): os.makedirs(f'{T}/b/{d}')
os.environ['BRAIN_TAKEOUT'] = T + '/tk'; os.makedirs(T + '/tk')
import brain, zipfile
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
print('OK')
