// "About us" view: who owns CV Insight, how to reach them, and a form to report a problem.
import { api } from './api.js';
import { each, esc, fmtDate, when } from './html.js';
import { teamCards } from './team.js';

export const TOPICS = {
  result: 'Something in a CV report is wrong',
  upload: 'My CV does not upload or cannot be read',
  speed: 'The analysis is slow or stops',
  account: 'Sign-in or my account',
  suggestion: 'A suggestion',
  other: 'Something else',
};

export const REPORT_FORM = 'problem-form';

export const reportStatus = (r) =>
  `<span class="badge badge--${r.resolved_at ? 'done' : 'medium'}">${r.resolved_at ? 'Resolved' : 'Open'}</span>`;

export async function aboutView() {
  const sent = await api.problemReports();
  return `
  <div class="about">
    <section class="panel">
      <h1 class="panel__title">About us</h1>
      <p>CV Insight reads a CV the way a recruiter and an applicant tracking system do, then says what
        is strong, what is missing and what to fix. It is made for the Jordanian job market, works in
        Arabic and English, and the AI runs on our own server.</p>
      <p class="muted small">A graduation project at Princess Sumaya University for Technology.</p>
      <h2 class="panel__subtitle">Owners and contact</h2>
      ${teamCards()}
    </section>
    <section class="panel">
      <h2 class="panel__title">Report a problem</h2>
      <p class="muted small">Something not working, or an idea to make it better? Write it here and it goes straight to us.</p>
      <form class="report-form" id="${REPORT_FORM}">
        <label class="field">
          <span class="field__label">What is it about?</span>
          <select class="input" name="topic">
            ${each(Object.entries(TOPICS), ([value, label]) => `<option value="${value}">${label}</option>`)}
          </select>
        </label>
        <label class="field">
          <span class="field__label">What happened?</span>
          <textarea class="input textarea" name="message" rows="6" minlength="10" maxlength="4000" required
            placeholder="What did you do, what did you expect, and what happened instead?"></textarea>
        </label>
        <p class="form-error" role="alert" hidden></p>
        <button class="btn btn--primary" type="submit">Send report</button>
      </form>
      ${when(
        sent.length,
        () => `<h3 class="panel__subtitle">Reports you sent</h3>
        <ul class="sent">${each(
          sent,
          (r) => `<li>
            <div class="line"><strong>${esc(TOPICS[r.topic] ?? r.topic)}</strong>${reportStatus(r)}
              <span class="muted small">${esc(fmtDate(r.created_at))}</span></div>
            <p class="small" dir="auto">${esc(r.message)}</p>
          </li>`,
        )}</ul>`,
      )}
    </section>
  </div>`;
}

/** Sends the form. A refused report stays on screen with the reason; returns true once sent. */
export async function sendReport(form, toast) {
  const button = form.querySelector('button[type="submit"]');
  const error = form.querySelector('.form-error');
  const { topic, message } = Object.fromEntries(new FormData(form));
  error.hidden = true;
  if (message.trim().length < 10) {
    error.textContent = 'Please describe the problem in a few words.';
    error.hidden = false;
    return false;
  }
  button.disabled = true;
  try {
    await api.sendProblemReport(topic, message);
    toast('Thank you, your report was sent');
    return true;
  } catch (err) {
    error.textContent = err.message.replace(/ \(\d+\)$/, '');
    error.hidden = false;
    button.disabled = false;
    return false;
  }
}
