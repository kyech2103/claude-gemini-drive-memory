// 보조 계정용: 매일 02시, 비공개 inbox_shared의 MEM_ 파일을 중계 폴더로 옮긴다.
// 매일 04시, 중계 폴더에서 삭제 태그가 붙은 파일을 휴지통으로 보낸다. 휴지통에서 30일 동안 복구할 수 있다.
// 붙여 넣고 저장한 뒤 실행 버튼을 한 번 누르면 예약까지 끝난다.

const PRIVATE_FOLDER_ID = '{{SECONDARY_FOLDER_ID}}'; // 보조 계정의 비공개 저장 폴더 (Gemini 저장 위치)
const RELAY_ID = '{{RELAY_ID}}'; // ai_brain_relay
const DELETE_TAG = 'done_MEM_';

// 맨 위 함수라 실행 버튼의 기본 선택이 된다. 다시 실행해도 예약은 함수마다 하나만 남는다
function installTrigger() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    const handler = t.getHandlerFunction();
    if (handler === 'moveToRelay' || handler === 'cleanupTagged') ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('moveToRelay').timeBased().atHour(2).nearMinute(0).everyDays(1).inTimezone('Asia/Seoul').create();
  ScriptApp.newTrigger('cleanupTagged').timeBased().atHour(4).nearMinute(0).everyDays(1).inTimezone('Asia/Seoul').create();
}

function moveToRelay() {
  const relay = DriveApp.getFolderById(RELAY_ID);
  const failed = [];
  // Gemini가 parent_id를 무시하고 내 드라이브 최상단에 저장할 때가 있어 최상단도 함께 본다
  [DriveApp.getFolderById(PRIVATE_FOLDER_ID), DriveApp.getRootFolder()].forEach(function (folder) {
    const files = folder.getFiles();
    while (files.hasNext()) {
      const file = files.next();
      if (file.getName().indexOf('MEM_') !== 0) continue;
      try {
        file.moveTo(relay);
      } catch (e) {
        failed.push(file.getName() + ': ' + e.message);
      }
    }
  });
  // 예외를 던지면 Apps Script가 실패 메일을 보낸다
  if (failed.length) throw new Error('이동 실패 ' + failed.length + '건\n' + failed.join('\n'));
}

function cleanupTagged() {
  const files = DriveApp.getFolderById(RELAY_ID).getFiles();
  const failed = [];
  while (files.hasNext()) {
    const file = files.next();
    if (file.getName().indexOf(DELETE_TAG) !== 0) continue;
    try {
      file.setTrashed(true);
    } catch (e) {
      failed.push(file.getName() + ': ' + e.message);
    }
  }
  if (failed.length) throw new Error('삭제 실패 ' + failed.length + '건\n' + failed.join('\n'));
}
