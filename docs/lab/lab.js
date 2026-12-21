'use strict';

const el = id => document.getElementById(id);
const panels = Array.from(document.querySelectorAll('main section'));
function selectPanel() {
  const current = panels.find(panel => '#' + panel.id === location.hash) || panels[0];
  for (const panel of panels) panel.hidden = panel !== current;
  for (const link of document.querySelectorAll('nav a')) {
    if (link.hash === '#' + current.id) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
}
selectPanel();
window.addEventListener('hashchange', selectPanel);

const resolutions = document.querySelectorAll('[data-res]');
for (const button of resolutions) {
  button.onclick = () => {
    const dpi = button.dataset.res;
    for (const other of resolutions) other.setAttribute('aria-pressed', String(other === button));
    el('sample').src = '../tistory/assets/2026-12-17/숫자-판독-' + dpi + '.webp';
    el('sample').alt = dpi + ' dpi로 저장한 문서의 끝 두 줄 확대본';
  };
}
el('reveal').onclick = () => {
  const hidden = el('answer').hidden = !el('answer').hidden;
  el('reveal').setAttribute('aria-expanded', String(!hidden));
  el('reveal').textContent = hidden ? '정답 확인' : '정답 숨기기';
};

// The files contain only the fixed exercise values, never a user's documents.
function download(name, rows) {
  const csv = rows.map(row => row.map(value => '"' + String(value).replaceAll('"', '""') + '"').join(',')).join('\r\n');
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob(['\ufeff', csv], {type:'text/csv;charset=utf-8'}));
  link.download = name + '.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1500);
}

function calculate() {
  const choice = el('scenario').selectedIndex;
  const monday = '2026-07-27', tuesday = '2026-07-28';
  const records = [
    [monday, '운영', '문의 답변', 30],
    [monday, '콘텐츠', '원고 교정', 45],
    [choice === 1 ? tuesday : monday, '운영', '문의 답변', choice === 2 ? 45 : 30],
    [tuesday, '운영', '재고 확인', 30],
  ];
  const unique = new Map();
  let conflict = false;
  el('rows').replaceChildren();
  for (const record of records) {
    const key = record.slice(0, 3).join('|');
    const previous = unique.get(key);
    const different = previous && previous[3] !== record[3];
    if (different) conflict = true;
    if (!previous) unique.set(key, record);
    const tr = el('rows').insertRow();
    for (const value of [record[0].slice(5).replace('-', '/'), ...record.slice(1),
      different ? '충돌' : previous ? '중복' : '유지']) tr.insertCell().textContent = value;
  }
  const kept = Array.from(unique.values());
  const minutes = kept.reduce((sum, r) => sum + (r[1] === '운영' ? r[3] : 0), 0);
  el('total').textContent = conflict ? '합계 보류 · 30분과 45분 중 어느 기록이 맞는지 확인하세요.'
    : '운영팀 ' + minutes + '분 · 전체 ' + kept.length + '건 유지';
  const headers = ['날짜','팀','업무','분'];
  el('input-file').onclick = () => download('work-log', [headers, ...records]);
  el('output-file').disabled = conflict;
  el('output-file').onclick = () => { if (!conflict) download('work-log-clean', [headers, ...kept]); };
}
el('scenario').onchange = calculate;
calculate();

const checks = Array.from(document.querySelectorAll('#skills input'));
function grade() {
  const count = checks.filter(item => item.checked).length;
  el('grade').textContent = count + ' / 3 확인' + (checks[2].checked ? '' : ' · 파일 변경 여부를 확인하세요.');
}
for (const item of checks) item.onchange = grade;
el('reset').onclick = () => {
  for (const item of checks) item.checked = false;
  grade();
};
el('rubric').onclick = () => download('agent-review', [
  ['과제','항목','판정','모델','스킬','근거'],
  ...checks.map(item => [el('prompt').value, item.parentElement.textContent, item.checked ? '확인' : '미확인','','',''])
]);
grade();
