# ai-brain-ops

AI Brain v2.0 주간 정제(Antigravity 클라우드 자동화)의 실행 코드.
파일 형식 정본은 Google Drive `1_AI_Brain/_sys/contract.md` 에 있다.

- `ops.py`: 결정론적 4단계 정제 엔진 (Python 표준 라이브러리만 사용, Apps Script Bridge + Mock 백엔드 지원)
- `verify.sh`: `mem`·`me.md`·`index.md` 교체 쓰기 전 무결성 검사기
- `ingest.md`: Antigravity 클라우드 자동화가 읽는 v2 정제 지시서 (LLM은 의미 판단만 수행)
- `test/verify_test.sh`: `verify.sh` 단위 테스트
- `test/test_ops.py`: `ops.py` 통합 테스트 (Mock Drive 기반)

환경변수 (Antigravity Remote Agents 프로젝트 설정):
- `AI_BRAIN_BRIDGE_URL`: 배포된 `brain-bridge.gs` 웹 앱 URL (`.../exec`)
- `AI_BRAIN_BRIDGE_TOKEN`: Apps Script Script Properties 의 `BRIDGE_TOKEN`

Network secrets (무인 클라우드 자동화 필수):
- `Allowed hosts`: `script.google.com, script.googleusercontent.com` (미등록 시 무인 컨테이너에서 DNS 해석 차단 발생)

로컬 테스트:
```bash
bash test/verify_test.sh
python3 test/test_ops.py
```
