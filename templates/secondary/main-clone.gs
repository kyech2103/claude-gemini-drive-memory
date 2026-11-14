// 본계정용: 매일 03시, 중계 폴더 ai_brain_relay의 MEM_ 파일을 본계정 inbox로 복제하고 원본 이름에 삭제 태그를 단다.
// 붙여 넣고 저장한 뒤 실행 버튼을 한 번 누르면 예약까지 끝난다.

const INBOX_ID = '{{INBOX_ID}}'; // 본계정 1_AI_Brain/inbox
const RELAY_ID = '{{RELAY_ID}}'; // ai_brain_relay
const DELETE_TAG = 'done_';

// 맨 위 함수라 실행 버튼의 기본 선택이 된다. 다시 실행해도 예약은 하나만 남는다
function installTrigger() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (t.getHandlerFunction() === 'cloneShared') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('cloneShared').timeBased().atHour(3).nearMinute(0).everyDays(1).inTimezone('Asia/Seoul').create();
}

function cloneShared() {
  const inbox = DriveApp.getFolderById(INBOX_ID);
  const failed = [];
  // Gemini가 parent_id를 무시하고 내 드라이브 최상단에 저장할 때가 있어 그 파일을 inbox로 옮긴다
  const stray = DriveApp.getRootFolder().getFiles();
  while (stray.hasNext()) {
    const file = stray.next();
    if (file.getName().indexOf('MEM_') !== 0) continue;
    try { file.moveTo(inbox); } catch (e) { failed.push(file.getName() + ': ' + e.message); }
  }

  const targets = [];
  const files = DriveApp.getFolderById(RELAY_ID).getFiles();
  while (files.hasNext()) {
    const file = files.next();
    if (file.getName().indexOf('MEM_') === 0) targets.push(file);
  }
  // 정제 작업은 같은 key에서 생성 시각이 가장 늦은 파일을 최신으로 보므로 오래된 것부터 복제한다
  targets.sort(function (a, b) { return a.getDateCreated() - b.getDateCreated(); });

  targets.forEach(function (file) {
    const name = file.getName();
    try {
      file.makeCopy(name, inbox);
      // 복제가 성공한 파일에만 태그가 붙어야 보조 계정 스크립트가 복제 안 된 원본을 지우지 않는다
      file.setName(DELETE_TAG + name);
    } catch (e) {
      failed.push(name + ': ' + e.message);
    }
  });
  // 예외를 던지면 Apps Script가 실패 메일을 보낸다
  if (failed.length) throw new Error('복제 실패 ' + failed.length + '건\n' + failed.join('\n'));
}
