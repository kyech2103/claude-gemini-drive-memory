// AI Brain v2.0 — 1_AI_Brain 폴더 격리형 Google Apps Script Web App
//
// [초기 설정]
// 1. script.google.com 에서 새 프로젝트를 만들고 이 파일 전체를 붙여 넣은 뒤 저장합니다.
// 2. 상단 함수 드롭다운에서 setupBrain 을 선택하고 [실행] 버튼을 누릅니다 (권한 승인 필요).
// 3. 실행 로그에 출력된 ids.env 블록을 복사해 설치 폴더의 ids.env 에 저장합니다.
// 4. [배포] > [새 배포] > 유형: [웹 앱]
//    - 실행 사용자: 나
//    - 액세스 권한: 모든 사용자
//    배포된 웹 앱 URL(.../exec)을 ids.env 와 Antigravity 환경변수 AI_BRAIN_BRIDGE_URL 에 넣습니다.
//    (URL 은 공개되어도 BRIDGE_TOKEN 없이는 모든 요청이 거부됩니다.)
//
// [보안 설계]
// - 모든 요청은 POST JSON { token, action, params } 이며 BRIDGE_TOKEN 과 상수 시간 비교합니다.
// - 모든 파일 읽기/쓰기/이동/휴지통은 1_AI_Brain 내부 허용 폴더로만 제한됩니다.
// - 영구 삭제 API 는 절대 사용하지 않으며 setTrashed(true) 만 사용합니다.
// - archive / _sys / root 파일은 trash_files 에서 원천 차단됩니다.

const ROOT_NAME = '1_AI_Brain';
const SUBFOLDERS = {
  inbox: 'inbox',
  archive: 'archive',
  mem: 'mem',
  tmp: '_tmp',
  sys: '_sys',
};
const MEM_OLD_NAME = 'old';
const BRIDGE_VERSION = '2.0';

// 맨 위 함수라 실행 버튼의 기본 선택이 된다. 기존 폴더와 파일은 절대 덮어쓰지 않는다.
function setupBrain() {
  const props = PropertiesService.getScriptProperties();
  const root = findOrCreateRootFolder_(ROOT_NAME);
  const rootId = root.getId();

  const ids = { ROOT_ID: rootId };
  const inbox = findOrCreateSubfolder_(root, SUBFOLDERS.inbox);
  const archive = findOrCreateSubfolder_(root, SUBFOLDERS.archive);
  const mem = findOrCreateSubfolder_(root, SUBFOLDERS.mem);
  const tmp = findOrCreateSubfolder_(root, SUBFOLDERS.tmp);
  const sys = findOrCreateSubfolder_(root, SUBFOLDERS.sys);
  const memOld = findOrCreateSubfolder_(mem, MEM_OLD_NAME);

  ids.INBOX_ID = inbox.getId();
  ids.ARCHIVE_ID = archive.getId();
  ids.MEM_ID = mem.getId();
  ids.MEMOLD_ID = memOld.getId();
  ids.TMP_ID = tmp.getId();
  ids.SYS_ID = sys.getId();

  const today = Utilities.formatDate(new Date(), 'Asia/Seoul', 'yyyy-MM-dd');
  const nowIso = new Date().toISOString();
  ensureRootFile_(root, '_status.md', 'v:1|run:' + nowIso + '|result:ok\nprocessed:0|held:0|backlog:0|versions:\n');
  ensureRootFile_(root, 'index.md', 'v:1|updated:' + today + '\n');
  ensureRootFile_(root, 'me.md', 'v:1|updated:' + today + '\n');

  let token = props.getProperty('BRIDGE_TOKEN');
  if (!token) {
    token = generateToken_();
  }
  ids.BRIDGE_TOKEN = token;
  props.setProperties(ids, false);

  Logger.log('=== AI Brain v2.0 setupBrain 완료 ===');
  Logger.log('아래 내용을 ids.env 에 복사하세요 (BRAIN, SINCE, BRAIN_HOME 은 필요에 맞게 조정):');
  Logger.log(
    'ROOT_ID=' + ids.ROOT_ID + '\n' +
    'INBOX_ID=' + ids.INBOX_ID + '\n' +
    'ARCHIVE_ID=' + ids.ARCHIVE_ID + '\n' +
    'MEM_ID=' + ids.MEM_ID + '\n' +
    'MEMOLD_ID=' + ids.MEMOLD_ID + '\n' +
    'SYS_ID=' + ids.SYS_ID + '\n' +
    'TMP_ID=' + ids.TMP_ID + '\n' +
    'BRIDGE_TOKEN=' + ids.BRIDGE_TOKEN
  );
  Logger.log('=== 웹 앱 배포 안내 ===');
  Logger.log('[배포] > [새 배포] > 유형: [웹 앱] / 실행 주체: 나 / 액세스 권한: 모든 사용자');
  Logger.log('배포 후 생성된 웹 앱 URL(.../exec)을 Antigravity 환경변수 AI_BRAIN_BRIDGE_URL 에, BRIDGE_TOKEN 을 AI_BRAIN_BRIDGE_TOKEN 에 등록하세요.');
}

// 토큰 재발급이 필요할 때 실행한다. 재발급 후 Antigravity 환경변수 AI_BRAIN_BRIDGE_TOKEN 도 함께 갱신한다.
function rotateToken() {
  const token = generateToken_();
  PropertiesService.getScriptProperties().setProperty('BRIDGE_TOKEN', token);
  Logger.log('새 BRIDGE_TOKEN: ' + token);
  Logger.log('Antigravity 환경변수 AI_BRAIN_BRIDGE_TOKEN 을 이 값으로 교체하세요.');
}

function doGet() {
  return jsonResponse_({ ok: false, error: 'POST only' });
}

function doPost(e) {
  try {
    if (!e || !e.postData || !e.postData.contents) {
      return jsonResponse_({ ok: false, error: 'empty body' });
    }
    let req;
    try {
      req = JSON.parse(e.postData.contents);
    } catch (parseErr) {
      return jsonResponse_({ ok: false, error: 'invalid json' });
    }

    const props = PropertiesService.getScriptProperties();
    const expectedToken = props.getProperty('BRIDGE_TOKEN') || '';
    const suppliedToken = typeof req.token === 'string' ? req.token : '';
    if (!expectedToken || !timingSafeEqual_(suppliedToken, expectedToken)) {
      return jsonResponse_({ ok: false, error: 'unauthorized' });
    }

    const cfg = loadConfig_(props);
    const action = req.action;
    const params = req.params || {};

    switch (action) {
      case 'ping':
        return jsonResponse_(handlePing_(cfg));
      case 'list_all':
        return jsonResponse_(handleListAll_(cfg));
      case 'read_batch':
        return jsonResponse_(handleReadBatch_(cfg, params));
      case 'write_file':
        return jsonResponse_(handleWriteFile_(cfg, params));
      case 'archive_file':
        return jsonResponse_(handleArchiveFile_(cfg, params));
      case 'trash_files':
        return jsonResponse_(handleTrashFiles_(cfg, params));
      case 'clean_duplicates':
        return jsonResponse_(handleCleanDuplicates_(cfg, params));
      default:
        return jsonResponse_({ ok: false, error: 'unknown action: ' + String(action) });
    }
  } catch (err) {
    return jsonResponse_({ ok: false, error: err && err.message ? err.message : String(err) });
  }
}

// ---------- 액션 구현 ----------

function handlePing_(cfg) {
  return {
    ok: true,
    version: BRIDGE_VERSION,
    rootId: cfg.rootId,
    folders: {
      inbox: cfg.inboxId,
      archive: cfg.archiveId,
      mem: cfg.memId,
      memOld: cfg.memOldId,
      tmp: cfg.tmpId,
      sys: cfg.sysId,
    },
  };
}

function handleListAll_(cfg) {
  const folderMap = {
    root: cfg.rootId,
    inbox: cfg.inboxId,
    archive: cfg.archiveId,
    mem: cfg.memId,
    memOld: cfg.memOldId,
    tmp: cfg.tmpId,
    sys: cfg.sysId,
  };
  const result = {};
  Object.keys(folderMap).forEach(function (key) {
    result[key] = listFolderFiles_(folderMap[key]);
  });
  return { ok: true, folders: result };
}

function handleReadBatch_(cfg, params) {
  const ids = Array.isArray(params.ids) ? params.ids : [];
  if (ids.length > 30) {
    throw new Error('read_batch max 30 ids');
  }
  const allAllowed = allFolderIds_(cfg);
  const files = {};
  const errors = {};

  ids.forEach(function (id) {
    if (typeof id !== 'string' || !id) {
      errors[String(id)] = 'invalid id';
      return;
    }
    try {
      const file = DriveApp.getFileById(id);
      if (file.isTrashed()) {
        errors[id] = 'file is trashed';
        return;
      }
      assertInsideFolders_(file, allAllowed, cfg);
      const mimeType = file.getMimeType();
      let content = '';
      if (mimeType === 'application/vnd.google-apps.document') {
        content = DocumentApp.openById(id).getBody().getText();
      } else {
        content = file.getBlob().getDataAsString('UTF-8');
      }
      files[id] = {
        name: file.getName(),
        mimeType: mimeType,
        createdTime: file.getDateCreated().toISOString(),
        modifiedTime: file.getLastUpdated().toISOString(),
        size: file.getSize(),
        content: content,
      };
    } catch (err) {
      errors[id] = err && err.message ? err.message : String(err);
    }
  });
  return { ok: true, files: files, errors: errors };
}

function handleWriteFile_(cfg, params) {
  const writable = {
    root: cfg.rootId,
    mem: cfg.memId,
    memOld: cfg.memOldId,
    sys: cfg.sysId,
    inbox: cfg.inboxId,
  };
  const folderKey = params.folder;
  if (!Object.prototype.hasOwnProperty.call(writable, folderKey)) {
    throw new Error('folder not writable: ' + String(folderKey));
  }
  const name = params.name;
  const content = typeof params.content === 'string' ? params.content : null;
  if (typeof name !== 'string' || !name || name.indexOf('/') !== -1 || name.indexOf('\\') !== -1) {
    throw new Error('invalid file name');
  }
  if (content === null) {
    throw new Error('content must be a string');
  }

  const targetFolderId = writable[folderKey];
  const targetFolder = DriveApp.getFolderById(targetFolderId);
  const expectedId = typeof params.expectedId === 'string' && params.expectedId ? params.expectedId : '';

  let existing = null;
  if (expectedId) {
    const candidate = DriveApp.getFileById(expectedId);
    if (!candidate.isTrashed()) {
      assertInsideFolders_(candidate, [targetFolderId], cfg);
      existing = candidate;
    }
  } else {
    const matches = findFilesByExactName_(targetFolder, name);
    if (matches.length === 1) {
      existing = matches[0];
    } else if (matches.length > 1) {
      throw new Error('duplicate files exist for ' + name + ' in ' + folderKey + '; run clean_duplicates first');
    }
  }

  if (existing) {
    const mime = existing.getMimeType() || '';
    if (mime.indexOf('text/') === 0) {
      // 텍스트 파일은 제자리 갱신으로 파일 ID·버전 이력을 보존하고 "(1).md" 중복을 방지한다.
      existing.setContent(content);
      if (existing.getName() !== name) {
        existing.setName(name);
      }
      return {
        ok: true,
        mode: 'updated',
        id: existing.getId(),
        name: existing.getName(),
        mimeType: existing.getMimeType(),
      };
    }

    // Google Doc 등 비텍스트 파일은 _tmp 검증 후 기존 파일을 휴지통으로 보내고 교체한다.
    const tmpFolder = DriveApp.getFolderById(cfg.tmpId);
    const created = tmpFolder.createFile(name, content, MimeType.PLAIN_TEXT);
    const createdMime = created.getMimeType() || '';
    if (createdMime.indexOf('text/') !== 0) {
      created.setTrashed(true);
      throw new Error('created file mimeType is not text/*: ' + createdMime);
    }
    existing.setTrashed(true);
    created.moveTo(targetFolder);
    return {
      ok: true,
      mode: 'replaced',
      id: created.getId(),
      name: created.getName(),
      mimeType: createdMime,
      replacedId: existing.getId(),
    };
  }

  const tmpFolder = DriveApp.getFolderById(cfg.tmpId);
  const created = tmpFolder.createFile(name, content, MimeType.PLAIN_TEXT);
  const createdMime = created.getMimeType() || '';
  if (createdMime.indexOf('text/') !== 0) {
    created.setTrashed(true);
    throw new Error('created file mimeType is not text/*: ' + createdMime);
  }
  created.moveTo(targetFolder);
  return {
    ok: true,
    mode: 'created',
    id: created.getId(),
    name: created.getName(),
    mimeType: createdMime,
  };
}

function handleArchiveFile_(cfg, params) {
  const id = params.id;
  const archiveName = params.archiveName;
  if (typeof id !== 'string' || !id) {
    throw new Error('invalid id');
  }
  if (typeof archiveName !== 'string' || !archiveName || archiveName.indexOf('/') !== -1 || archiveName.indexOf('\\') !== -1) {
    throw new Error('invalid archiveName');
  }

  const archiveFolder = DriveApp.getFolderById(cfg.archiveId);
  const existingArchived = findFilesByExactName_(archiveFolder, archiveName);
  if (existingArchived.length > 0) {
    return { ok: true, mode: 'already_archived', id: existingArchived[0].getId() };
  }

  const file = DriveApp.getFileById(id);
  if (file.isTrashed()) {
    throw new Error('file is trashed: ' + id);
  }
  assertInsideFolders_(file, [cfg.inboxId], cfg);

  try {
    // 반드시 moveTo 를 먼저 실행한 뒤 성공했을 때만 setName 한다 (실패 시 inbox 원본 이름 보호).
    file.moveTo(archiveFolder);
    file.setName(archiveName);
    return { ok: true, mode: 'moved', id: file.getId(), archiveName: archiveName };
  } catch (moveErr) {
    const copy = file.makeCopy(archiveName, archiveFolder);
    return {
      ok: true,
      mode: 'copied',
      id: id,
      copyId: copy.getId(),
      archiveName: archiveName,
      moveError: moveErr && moveErr.message ? moveErr.message : String(moveErr),
    };
  }
}

function handleTrashFiles_(cfg, params) {
  const allowedKeys = {
    tmp: cfg.tmpId,
    inbox: cfg.inboxId,
    mem: cfg.memId,
    memOld: cfg.memOldId,
  };
  const requestedFolders = Array.isArray(params.allowedFolders) ? params.allowedFolders : [];
  if (requestedFolders.length === 0) {
    throw new Error('allowedFolders is required');
  }
  const allowedIds = [];
  requestedFolders.forEach(function (k) {
    if (!Object.prototype.hasOwnProperty.call(allowedKeys, k)) {
      throw new Error('trash not allowed in folder: ' + String(k));
    }
    allowedIds.push(allowedKeys[k]);
  });

  const ids = Array.isArray(params.ids) ? params.ids : [];
  const trashed = [];
  const errors = {};
  ids.forEach(function (id) {
    if (typeof id !== 'string' || !id) {
      errors[String(id)] = 'invalid id';
      return;
    }
    try {
      const file = DriveApp.getFileById(id);
      if (file.isTrashed()) {
        trashed.push(id);
        return;
      }
      assertInsideFolders_(file, allowedIds, cfg);
      file.setTrashed(true);
      trashed.push(id);
    } catch (err) {
      errors[id] = err && err.message ? err.message : String(err);
    }
  });
  return { ok: true, trashed: trashed, errors: errors };
}

function handleCleanDuplicates_(cfg, params) {
  const allowedKeys = {
    mem: cfg.memId,
    memOld: cfg.memOldId,
    archive: cfg.archiveId,
  };
  const folders = Array.isArray(params.folders) ? params.folders : ['mem', 'memOld', 'archive'];
  const trashed = [];
  folders.forEach(function (key) {
    if (!Object.prototype.hasOwnProperty.call(allowedKeys, key)) {
      throw new Error('clean_duplicates not allowed in folder: ' + String(key));
    }
    const folder = DriveApp.getFolderById(allowedKeys[key]);
    const byName = {};
    const it = folder.getFiles();
    while (it.hasNext()) {
      const f = it.next();
      if (f.isTrashed()) continue;
      const n = f.getName();
      if (!byName[n]) byName[n] = [];
      byName[n].push({
        file: f,
        id: f.getId(),
        name: n,
        modified: f.getLastUpdated().getTime(),
        created: f.getDateCreated().getTime(),
      });
    }
    Object.keys(byName).forEach(function (n) {
      const list = byName[n];
      if (list.length <= 1) return;
      list.sort(function (a, b) {
        if (b.modified !== a.modified) return b.modified - a.modified;
        return b.created - a.created;
      });
      // 가장 최신 1개만 남기고 나머지는 휴지통으로 보낸다.
      for (let i = 1; i < list.length; i++) {
        list[i].file.setTrashed(true);
        trashed.push({ folder: key, name: n, id: list[i].id });
      }
    });
  });
  return { ok: true, trashed: trashed };
}

// ---------- 내부 헬퍼 ----------

function loadConfig_(props) {
  const cfg = {
    rootId: props.getProperty('ROOT_ID') || '',
    inboxId: props.getProperty('INBOX_ID') || '',
    archiveId: props.getProperty('ARCHIVE_ID') || '',
    memId: props.getProperty('MEM_ID') || '',
    memOldId: props.getProperty('MEMOLD_ID') || '',
    tmpId: props.getProperty('TMP_ID') || '',
    sysId: props.getProperty('SYS_ID') || '',
  };
  Object.keys(cfg).forEach(function (k) {
    if (!cfg[k]) {
      throw new Error('bridge not initialized; run setupBrain() first (missing ' + k + ')');
    }
  });
  return cfg;
}

function allFolderIds_(cfg) {
  return [cfg.rootId, cfg.inboxId, cfg.archiveId, cfg.memId, cfg.memOldId, cfg.tmpId, cfg.sysId];
}

function assertInsideFolders_(file, allowedFolderIds, cfg) {
  const allowedSet = {};
  allowedFolderIds.forEach(function (id) { allowedSet[id] = true; });
  const parents = file.getParents();
  while (parents.hasNext()) {
    const p = parents.next();
    if (allowedSet[p.getId()] && isUnderRoot_(p, cfg.rootId)) {
      return true;
    }
  }
  throw new Error('access denied: file ' + file.getId() + ' is outside allowed 1_AI_Brain folders');
}

function isUnderRoot_(folder, rootId) {
  if (folder.getId() === rootId) return true;
  const parents = folder.getParents();
  while (parents.hasNext()) {
    const p = parents.next();
    if (p.getId() === rootId) return true;
    // mem/old 는 2단계 깊이이므로 1단계 상위까지 확인한다.
    const grand = p.getParents();
    while (grand.hasNext()) {
      if (grand.next().getId() === rootId) return true;
    }
  }
  return false;
}

function listFolderFiles_(folderId) {
  const folder = DriveApp.getFolderById(folderId);
  const out = [];
  const it = folder.getFiles();
  while (it.hasNext()) {
    const f = it.next();
    if (f.isTrashed()) continue;
    out.push({
      id: f.getId(),
      name: f.getName(),
      mimeType: f.getMimeType(),
      createdTime: f.getDateCreated().toISOString(),
      modifiedTime: f.getLastUpdated().toISOString(),
      size: f.getSize(),
    });
  }
  return out;
}

function findFilesByExactName_(folder, name) {
  const out = [];
  const it = folder.getFilesByName(name);
  while (it.hasNext()) {
    const f = it.next();
    if (!f.isTrashed()) out.push(f);
  }
  return out;
}

function findOrCreateRootFolder_(name) {
  const root = DriveApp.getRootFolder();
  const matches = [];
  const it = root.getFoldersByName(name);
  while (it.hasNext()) {
    const f = it.next();
    if (!f.isTrashed()) matches.push(f);
  }
  if (matches.length > 1) {
    throw new Error('내 드라이브 최상단에 ' + name + ' 폴더가 ' + matches.length + '개 있습니다. 하나로 정리한 뒤 다시 실행하세요.');
  }
  return matches.length === 1 ? matches[0] : root.createFolder(name);
}

function findOrCreateSubfolder_(parent, name) {
  const matches = [];
  const it = parent.getFoldersByName(name);
  while (it.hasNext()) {
    const f = it.next();
    if (!f.isTrashed()) matches.push(f);
  }
  if (matches.length > 1) {
    throw new Error(parent.getName() + ' 안에 ' + name + ' 폴더가 ' + matches.length + '개 있습니다. 하나로 정리한 뒤 다시 실행하세요.');
  }
  return matches.length === 1 ? matches[0] : parent.createFolder(name);
}

function ensureRootFile_(root, name, content) {
  const existing = findFilesByExactName_(root, name);
  if (existing.length === 0) {
    root.createFile(name, content, MimeType.PLAIN_TEXT);
  }
}

function generateToken_() {
  const seed = Utilities.getUuid() + ':' + Utilities.getUuid() + ':' + new Date().getTime() + ':' + Math.random();
  const bytes = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, seed, Utilities.Charset.UTF_8);
  return Utilities.base64EncodeWebSafe(bytes).replace(/=+$/, '');
}

function timingSafeEqual_(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string') return false;
  let diff = a.length ^ b.length;
  const maxLen = Math.max(a.length, b.length);
  for (let i = 0; i < maxLen; i++) {
    const ca = i < a.length ? a.charCodeAt(i) : 0;
    const cb = i < b.length ? b.charCodeAt(i) : 0;
    diff |= ca ^ cb;
  }
  return diff === 0;
}

function jsonResponse_(obj) {
  return ContentService
    .createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}
