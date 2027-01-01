'use strict';

async function requestActivity(id, action, body) {
 const response = await fetch('/api/activite-locale/' + action + '?id=' + encodeURIComponent(id), {
  method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
 });
 const data = await response.json();
 if (!response.ok) throw new Error(data.error || 'Activité indisponible');
 return data;
}

function showInvitationGroups(section, view) {
 const {invitations, per_sheet: perSheet} = view.practice;
 let sheets = 0;
 const controls = add(section, 'div', 'step-controls');
 const more = add(controls, 'button', 'button-link', view.labels.add_sheet);
 const less = add(controls, 'button', 'button-link', view.labels.undo_sheet);
 window.EkoleIcons?.prepend(more, 'document');
 window.EkoleIcons?.prepend(less, 'retry');
 more.type = less.type = 'button';
 const groups = add(section, 'ol', 'invitation-groups');
 const count = add(section, 'div', 'invitation-count');
 count.setAttribute('role', 'status');
 const label = add(count, 'span');
 const isMila = view.id === 'invitations-mila' && view.revision === 2 && invitations === 6 && perSheet === 2;
 const summary = isMila ? add(count, 'p', 'invitation-summary', view.locale === 'en'
  ? 'Mila needs 3 sheets. She has 2 and needs 1 more.'
  : 'Il faut 3 feuilles. Mila en a 2. Il lui en manque 1.') : null;
 function renderGroups() {
  groups.replaceChildren();
  for (let i = 0; i < sheets; i++) {
   const size = Math.min(perSheet, invitations - i * perSheet);
   const sheet = add(groups, 'li', '', '● '.repeat(size).trim());
   sheet.setAttribute('aria-label', size + (size === 1 ? ' invitation' : ' invitations'));
  }
  const placed = Math.min(invitations, sheets * perSheet);
  label.textContent = view.labels.placement.replace('{placed}', placed).replace('{total}', invitations);
  count.classList.toggle('complete', placed === invitations);
  if (summary) summary.hidden = placed !== invitations;
  count.querySelector('.ekole-icon')?.remove();
  if (placed === invitations) window.EkoleIcons?.prepend(count, 'check');
  more.disabled = placed === invitations;
  less.disabled = sheets === 0;
 }
 more.onclick = () => { sheets++; renderGroups(); };
 less.onclick = () => { sheets--; renderGroups(); };
 renderGroups();
}

async function renderLocalActivity(root, course, retour) {
 const mode = current().get('mode') === 'bilan' ? 'bilan' : 'pratique';
 const available = course.activites_locales || [];
 const options = available.filter(item => !item.seance);
 const selected = available.find(item => item.id === current().get('activite')) || options[0] || available[0];
 if (!selected) return;
 const locale = selected.locale || (current().get('langue') === 'en' ? 'en' : 'fr-CA');
 const id = selected.id;
 const request = (action, body) => requestActivity(id, action, body);
 const section = add(root, 'section', 'lesson-panel');
 section.lang = locale;
 const mission = current().get('mission');
 const step = current().get('etape');
 const fromMission = selected.seance && /^[a-z0-9-]+$/.test(mission||'') && /^[a-z0-9-]+$/.test(step||'');
 const context = fromMission ? {mission, etape:step, ...(current().get('equipe')==='1'?{equipe:'1'}:{})} : {};
 if(fromMission){
  const back=add(section,'a','button-link','Retour à ma mission');
  back.href='/mission-apercu/?'+new URLSearchParams(context);
 }
 let view;
 try {
  view = await fetchJson('/api/activite-locale.json?' + new URLSearchParams({locale, id}));
 } catch (_) {
  add(section, 'p', 'warning', 'Activité indisponible.');
  return;
 }
 const link = (host, label, nextMode, nextLocale, activityId = id) =>
  a(host, label, ctxLink(course.id, retour, {vue: 'activite', mode: nextMode, langue: nextLocale,
                                           activite: activityId, ...context}), 'button-link');
 if (selected.seance) {
  a(section, locale === 'en' ? '← Back to the session' : '← Retour à la séance',
    ctxLink(course.id, retour, {vue: 'seances', seance: selected.seance, ...context}), 'back-link');
 } else if (options.length > 1) {
  const chooser = add(section, 'nav', 'step-controls');
  chooser.setAttribute('aria-label', locale === 'en' ? 'Activities' : 'Activités');
  for (const option of options) {
   const item = link(chooser, option.titre, 'pratique', locale, option.id);
   if (option.id === id) item.setAttribute('aria-current', 'page');
  }
 }
 const nav = add(section, 'nav', 'step-controls');
 const practice = link(nav, view.labels.pratique, 'pratique', locale);
 const bilan = link(nav, view.labels.bilan, 'bilan', locale);
 nav.setAttribute('aria-label', locale === 'en' ? 'Activity mode' : 'Mode de l’activité');
 (mode === 'bilan' ? bilan : practice).setAttribute('aria-current', 'page');
 window.EkoleIcons?.prepend(practice, 'pencil');
 window.EkoleIcons?.prepend(bilan, 'document');
 if (!selected.seance) {
  const language = link(nav, locale === 'en' ? 'Français' : 'English', mode, locale === 'en' ? 'fr-CA' : 'en');
  language.lang = locale === 'en' ? 'fr-CA' : 'en';
 }
 if (selected.spek) {
  const page = add(nav, 'a', 'button-link', locale === 'en' ? 'Spek page' : 'Fiche Spek');
  page.href = '/apercus-spek/' + encodeURIComponent(id) + '/' + (locale === 'en' ? 'en' : 'fr') + '/index.html';
  window.EkoleIcons?.prepend(page, 'document');
 }

 add(section, 'h2', 'lesson-title', view.title);
 add(section, 'p', 'small-note', view.limits);
 add(section, 'p', '', view.objective);
 if (view.character) add(section, 'p', 'review-note', view.character);
 add(section, 'p', '', view.cases[mode]);
 if (mode === 'pratique') {
  const guide = add(section, 'ol');
  for (const step of [view.group, view.compare, view.reflection]) add(guide, 'li', '', step);
  if (view.practice) showInvitationGroups(section, view);
 }
 const actions = add(section, 'div');
 const result = add(section, 'div');
 result.setAttribute('aria-live', 'polite');
 result.tabIndex = -1;
 const start = add(actions, 'button', 'button-link primary', view.labels[mode]);
 start.type = 'button';
 const storageKey = ['ekole-local-activity', view.id, view.revision, locale, mode].join(':');
 const fail = error => { result.textContent = error.message; };

 function display(outcome, token) {
  result.replaceChildren();
  if (outcome.status === 'awaiting_release') {
   const pending = add(result, 'p', 'review-note campus-activity-status', view.labels.pending);
   window.EkoleIcons?.prepend(pending, 'feedback');
   const refresh = add(result, 'button', 'button-link', view.labels.refresh);
   window.EkoleIcons?.prepend(refresh, 'feedback');
   refresh.type = 'button';
   refresh.onclick = async () => {
    refresh.disabled = true;
    try { display(await request('result', {attempt_id: token}), token); }
    catch (error) { refresh.disabled = false; add(result, 'p', 'warning', error.message); }
   };
   return;
  }
  if (outcome.score !== null) {
   const score = add(result, 'p', 'campus-activity-status', view.labels.score + ' · ' + outcome.score + '/' + outcome.max_points);
   const icon = mode === 'bilan' ? 'feedback' : outcome.score === outcome.max_points ? 'check' : 'retry';
   window.EkoleIcons?.prepend(score, icon);
  }
  for (const item of outcome.items) {
   add(result, 'strong', '', view.prompts[item.item_id]);
   const feedback = item.status === 'pending_review' ? view.labels.review : item.feedback;
   add(result, 'p', '', feedback);
  }
  if (mode === 'pratique') {
   start.textContent = view.labels.restart;
   window.EkoleIcons?.prepend(start, 'retry');
   start.hidden = false;
   start.disabled = false;
  }
 }

 start.onclick = async () => {
  start.disabled = true;
  result.replaceChildren();
  try {
   const {attempt_id, exam} = await request('start', {locale, mode});
   start.hidden = true;
   const form = add(actions, 'form', 'activity-form');
   const fields = exam.items.map(item => activityField(form, item));
   const submit = add(form, 'button', 'button-link primary', view.labels.submit);
   submit.type = 'submit';
   form.onsubmit = async event => {
    event.preventDefault();
    if (submit.getAttribute('aria-disabled') === 'true' || fields.some(field => !field.valid())) return;
    submit.setAttribute('aria-disabled', 'true');
    const attempt = {format: 'inkui.attempt/1.0', exam_id: exam.exam_id, exam_digest: exam.exam_digest,
                     answers: Object.fromEntries(fields.map(field => [field.id, field.value()]))};
    try {
     const outcome = await request('submit', {attempt_id, attempt});
     try { sessionStorage.setItem(storageKey, attempt_id); } catch (_) {}
     const returnFocus = form.contains(document.activeElement);
     form.remove();
     display(outcome, attempt_id);
     if (returnFocus) result.focus();
    } catch (error) {
     fail(error);
     submit.removeAttribute('aria-disabled');
    }
   };
   fields[0]?.focus();
  } catch (error) {
   fail(error);
   start.disabled = false;
  }
 };

 let previous;
 try { previous = sessionStorage.getItem(storageKey); } catch (_) {}
 if (previous) {
  start.disabled = true;
  try {
   display(await request('result', {attempt_id: previous}), previous);
   if (mode === 'bilan') start.hidden = true;
  } catch (_) {
   start.disabled = false;
  }
 }
}


function activityField(form, item) {
 if (item.kind === 'single_choice' || item.kind === 'multiple_choice') {
  const multiple = item.kind === 'multiple_choice';
  const group = add(form, 'fieldset', 'activity-options');
  add(group, 'legend', '', item.prompt);
  const inputs = item.options.map(option => {
   const label = add(group, 'label');
   const input = add(label, 'input');
   input.type = multiple ? 'checkbox' : 'radio';
   input.name = item.id;
   input.value = option.id;
   input.required = !multiple;
   add(label, 'span', '', option.text);
   return input;
  });
  const values = () => inputs.filter(input => input.checked).map(input => input.value);
  const validate = () => {
   inputs[0].setCustomValidity(multiple && !values().length
    ? (form.closest('[lang]').lang === 'en' ? 'Select at least one option.' : 'Choisis au moins une réponse.') : '');
  };
  for (const input of inputs) input.addEventListener('change', validate);
  return {id:item.id, value:() => multiple ? values() : values()[0],
          valid:() => { validate(); return inputs[0].reportValidity(); }, focus:() => inputs[0].focus()};
 }
 const label = add(form, 'label', '', item.prompt);
 const input = add(label, item.kind === 'rubric' ? 'textarea' : 'input');
 input.required = true;
 input.maxLength = item.kind === 'rubric' ? 2000 : 32;
 if (item.kind === 'numeric') input.inputMode = 'decimal';
 return {id:item.id, value:() => input.value.trim(), valid:() => input.reportValidity(), focus:() => input.focus()};
}

function renderReviewedBank(root, course, canStart) {
 const section = add(root, 'section', 'lesson-panel');
 section.lang = 'fr-CA';
 add(section, 'h2', 'lesson-title', 'Questions relues pour essai local');
 add(section, 'p', 'small-note', 'Tes réponses seront lues par la personne responsable de cet essai.');
 const start = add(section, 'button', 'button-link primary', 'Commencer');
 start.type = 'button';
 start.hidden = !canStart;
 const result = add(section, 'div');
 result.setAttribute('aria-live', 'polite');
 result.tabIndex = -1;
 const key = 'ekole-reviewed-bank:' + course.id;
 function show(outcome, token) {
  result.replaceChildren();
  if (outcome.status === 'awaiting_release') {
   add(result, 'p', '', 'Réponses remises. La rétroaction sera disponible après la revue.');
   const refresh = add(result, 'button', 'button-link', 'Actualiser le résultat');
   refresh.type = 'button';
   refresh.onclick = async () => {
    refresh.disabled = true;
    try { show(await requestActivity('', 'result', {attempt_id: token}), token); }
    catch (error) { add(result, 'p', 'warning', error.message); refresh.disabled = false; }
   };
  } else {
   add(result, 'p', '', 'Résultat de l’essai · ' + outcome.score + '/' + outcome.max_points);
   for (const item of outcome.items) {
    add(result, 'p', '', item.feedback);
    add(result, 'p', 'hint', item.next_step);
   }
   start.hidden = !canStart;
  }
 }
 start.onclick = async () => {
  start.disabled = true;
  result.replaceChildren();
  try {
   const response = await fetch('/api/banques-locales/start', {method:'POST',
    headers:{'Content-Type':'application/json'}, body:JSON.stringify({cours:course.id})});
   const {exam, attempt_id: token, error} = await response.json();
   if (!response.ok) throw new Error(error);
   start.hidden = true;
   const form = add(section, 'form', 'activity-form');
   const fields = exam.items.map(item => {
    if (item.stimulus) add(form, 'p', 'review-note', item.stimulus);
    return activityField(form, item);
   });
   const submit = add(form, 'button', 'button-link primary', 'Remettre');
   submit.type = 'submit';
   form.onsubmit = async event => {
    event.preventDefault();
    if (submit.getAttribute('aria-disabled') === 'true' || fields.some(field => !field.valid())) return;
    submit.setAttribute('aria-disabled', 'true');
    try {
     const attempt = {format:'inkui.attempt/1.0', exam_id:exam.exam_id, exam_digest:exam.exam_digest,
                      answers:Object.fromEntries(fields.map(field => [field.id, field.value()]))};
     const outcome = await requestActivity('', 'submit', {attempt_id:token, attempt});
     try { sessionStorage.setItem(key, token); } catch (_) {}
     const returnFocus = form.contains(document.activeElement);
     form.remove();
     show(outcome, token);
     if (returnFocus) result.focus();
    } catch (error) { result.textContent = error.message; submit.removeAttribute('aria-disabled'); }
   };
   fields[0]?.focus();
  } catch (error) { result.textContent = error.message; }
  finally { start.disabled = false; }
 };
 let previous;
 try { previous = sessionStorage.getItem(key); } catch (_) {}
 if (previous) {
  start.hidden = true;
  requestActivity('', 'result', {attempt_id: previous}).then(outcome => show(outcome, previous),
                                                           () => {start.hidden = !canStart;});
 }
}
