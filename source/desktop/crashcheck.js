// Crash Check: shows what Windows and MSFS recorded about crashes. Everything here is read-only.
let crashResult = null;
let crashRequest = 0;

function crashNode(tag, text = '', className = '') {
  const node = document.createElement(tag); node.textContent = text; if (className) node.className = className; return node;
}
function crashTime(value) {
  const time = document.createElement('time'); time.dateTime = value;
  time.textContent = new Date(value).toLocaleString(undefined, {day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit'});
  return time;
}
function crashSteps(steps) {
  const list = document.createElement('ol'); list.className = 'crash-steps';
  list.append(...steps.map(step => {
    const item = crashNode('li', step.text);
    if (step.page) {
      const open = crashNode('button', `${step.label} →`, 'text-button'); open.type = 'button'; open.dataset.task = '';
      open.onclick = () => openHelpDestination(step.page); item.append(' ', open);
    }
    return item;
  }));
  return list;
}
function crashEntry(row) {
  const item = crashNode('li', '', `journal-entry crash-${row.confidence.toLowerCase()}`);
  const heading = crashNode('div', '', 'journal-entry-heading');
  heading.append(crashNode('span', {Likely: 'Likely cause', Possible: 'Possible cause', Unclear: 'Cause unclear'}[row.confidence], 'journal-tag'), crashTime(row.when));
  item.append(heading, crashNode('h3', row.title), crashNode('p', [`${row.edition}${row.version ? ` ${row.version}` : ''}`, row.situation].filter(Boolean).join(' · ')));
  if (row.evidence.length) {
    const evidence = crashNode('ul', '', 'crash-evidence'); evidence.append(...row.evidence.map(text => crashNode('li', text))); item.append(evidence);
  }
  const more = document.createElement('details'); more.append(crashNode('summary', 'What to try'), crashSteps(row.steps));
  const technical = [row.module && `File: ${row.module}`, row.code && `Error code: ${row.code}`].filter(Boolean).join(' · ');
  if (technical) more.append(crashNode('p', technical));
  item.append(more);
  return item;
}
function renderCrashCheck() {
  const {headline, crashes, pc, notes, checked, days} = crashResult;
  const badge = el('crash-state'); badge.className = `tool-state ${headline.state}`;
  badge.textContent = headline.state === 'ready' ? 'All clear' : {Likely: 'Likely cause', Possible: 'Possible cause', Unclear: 'Cause unclear'}[headline.confidence];
  el('crash-headline').textContent = headline.title; el('crash-detail').textContent = headline.detail;
  el('crash-next').replaceChildren(...(headline.steps.length ? [crashNode('h4', 'What to try first'), crashSteps(headline.steps)] : []));
  el('crash-result').hidden = false;
  el('crash-notes').textContent = notes.join(' '); el('crash-notes').hidden = !notes.length;
  el('crash-checked').textContent = `Checked at ${new Date(checked).toLocaleTimeString(undefined, {hour: '2-digit', minute: '2-digit'})}. Nothing was changed.`;
  el('crash-count').textContent = crashes.length ? `${crashes.length} in the last ${days} days, newest first. Matching records show timing, not proof.` : `None in the last ${days} days.`;
  el('crash-list').replaceChildren(...crashes.map(crashEntry)); el('crash-list').hidden = !crashes.length;
  el('crash-pc-empty').hidden = !!pc.length;
  el('crash-pc').replaceChildren(...pc.map(row => {
    const item = document.createElement('li'), copy = document.createElement('div');
    copy.append(crashNode('strong', row.title), crashNode('p', row.detail)); item.append(copy, crashTime(row.when)); return item;
  }));
  el('crash-export').disabled = false;
}
async function showCrashCheck() {
  const revision = ++crashRequest;
  el('crash-checked').textContent = 'Reading Windows and MSFS crash records…';
  let result;
  try { result = await api.crashCheck(Number(el('crash-days').value)); }
  catch (error) { if (revision === crashRequest) el('crash-checked').textContent = 'The check did not finish. Try again.'; throw error; }
  if (revision !== crashRequest) return;
  crashResult = result; renderCrashCheck();
}
el('crash-days').onchange = () => perform(showCrashCheck);
el('crash-refresh').onclick = () => perform(showCrashCheck);
el('crash-export').onclick = () => perform(async () => {
  const result = await api.exportCrashReport(Number(el('crash-days').value));
  if (!result.cancelled) message('Crash report saved. It includes aircraft and program names, so read it before sharing.');
});
