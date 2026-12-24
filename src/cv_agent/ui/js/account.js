// "My account" view: change password, two-factor login on or off, delete the account.
import { api } from './api.js';
import { clearSession, updateUser } from './auth-service.js';
import { icon } from './components.js';
import { each, esc, when } from './html.js';
import { PASSWORD_RULE, passwordIsStrong } from './password.js';
import qrcode from './vendor/qrcode.js';

let setup = null; // { secret, uri } while the QR code is on screen
let backupCodes = null; // shown once, right after two-factor is turned on

export async function accountView() {
  const { user } = await api.me();
  updateUser(user);
  return `
  <div class="admin-grid">
    <section class="panel">
      <h1 class="panel__title">Two-factor login ${
        user.two_factor_enabled
          ? '<span class="badge badge--done">On</span>'
          : '<span class="badge badge--queued">Off</span>'
      }</h1>
      ${backupCodes ? backupCodesHtml() : user.two_factor_enabled ? turnOffHtml() : setup ? scanHtml() : introHtml()}
    </section>
    <section class="panel">
      <h2 class="panel__title">Change password</h2>
      <form class="account-form" id="password-form">
        ${passwordField('current_password', 'Current password', 'current-password')}
        ${passwordField('new_password', 'New password', 'new-password')}
        <p class="muted small">${esc(PASSWORD_RULE)}</p>
        ${passwordField('repeat_password', 'New password again', 'new-password')}
        <p class="form-error" role="alert" hidden></p>
        <button class="btn btn--primary" type="submit">Change password</button>
        <p class="muted small">Your other devices will be signed out.</p>
      </form>
    </section>
    <section class="panel">
      <h2 class="panel__title">Delete my account</h2>
      <p>This deletes your account, your CVs and all your reports. It cannot be undone.</p>
      <form class="account-form" id="delete-form">
        ${passwordField('password', 'Your password', 'current-password')}
        <p class="form-error" role="alert" hidden></p>
        <button class="btn btn--danger" type="submit">Delete my account</button>
      </form>
    </section>
  </div>`;
}

const passwordField = (name, label, autocomplete) => `
  <label class="field">
    <span class="field__label">${label}</span>
    <input class="input" type="password" name="${name}" autocomplete="${autocomplete}" maxlength="128" required />
  </label>`;

const introHtml = () => `
  <p>Signing in will ask for your password and a 6-digit code from your phone. Someone who learns
    your password still cannot get in without your phone.</p>
  <p class="muted small">You need a free authenticator app, such as Google Authenticator or Microsoft Authenticator.</p>
  <button type="button" class="btn btn--primary" data-account="setup">${icon('shield')} Turn on two-factor login</button>`;

function qrSvg(text) {
  const qr = qrcode(0, 'M'); // 0 = pick the smallest size that fits
  qr.addData(text);
  qr.make();
  return qr.createSvgTag({ cellSize: 5, margin: 20, scalable: true });
}

const scanHtml = () => `
  <ol class="steps">
    <li>Open the authenticator app on your phone and choose to add an account.</li>
    <li>Scan this code:
      <div class="qr">${qrSvg(setup.uri)}</div>
      <span class="muted small">Cannot scan it? Type this key into the app: <code>${esc(setup.secret.match(/.{1,4}/g).join(' '))}</code></span></li>
    <li>Type the 6-digit code the app shows:
      <form class="inline-form" id="code-form">
        <input class="input" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="7" placeholder="123456" aria-label="6-digit code" required />
        <button class="btn btn--primary" type="submit">Turn on</button>
      </form>
      <p class="form-error" role="alert" hidden></p></li>
  </ol>
  <button type="button" class="link-btn" data-account="cancel">Cancel</button>`;

const backupCodesHtml = () => `
  <p><strong>Two-factor login is on. Save these backup codes now.</strong> They will not be shown again.</p>
  <p class="muted small">If you lose your phone, type one of them instead of the 6-digit code. Each works once.</p>
  <ul class="backup-codes">${each(backupCodes, (code) => `<li><code>${esc(code)}</code></li>`)}</ul>
  <div class="actions">
    <button type="button" class="btn btn--secondary btn--sm" data-account="copy">${icon('copy')} Copy</button>
    <button type="button" class="btn btn--primary btn--sm" data-account="saved">I saved them</button>
  </div>`;

const turnOffHtml = () => `
  <p>Signing in asks for your password and a code from your phone.</p>
  <p class="muted small">Changing phones? Turn it off here, then turn it on again with the new phone.</p>
  <form class="account-form" id="disable-form">
    ${passwordField('password', 'Your password', 'current-password')}
    <p class="form-error" role="alert" hidden></p>
    <button class="btn btn--danger" type="submit">Turn off two-factor login</button>
  </form>`;

/** Handles the buttons on this page. Returns true when the page must be drawn again. */
export async function accountClick(action, toast) {
  if (action === 'copy') {
    await navigator.clipboard.writeText(backupCodes.join('\n'));
    toast('Backup codes copied');
    return false;
  }
  if (action === 'setup') setup = await api.twoFactorSetup();
  if (action === 'cancel') setup = null;
  if (action === 'saved') backupCodes = null;
  return true;
}

/** Forget the QR code and backup codes when the user leaves the page. */
export function leaveAccount() {
  setup = null;
  backupCodes = null;
}

const forms = {
  'code-form': async ({ code }) => {
    backupCodes = (await api.twoFactorEnable(code)).backup_codes;
    setup = null;
  },
  'disable-form': async ({ password }, toast) => {
    await api.twoFactorDisable(password);
    toast('Two-factor login is off');
  },
  'delete-form': async ({ password }) => {
    await api.deleteAccount(password);
    clearSession();
    location.replace('/');
    return false; // leaving the page, so nothing to draw again
  },
  'password-form': async (values, toast) => {
    if (!passwordIsStrong(values.new_password)) throw new Error(PASSWORD_RULE);
    if (values.new_password !== values.repeat_password) throw new Error('The two new passwords are not the same.');
    await api.changePassword(values.current_password, values.new_password);
    toast('Password changed');
  },
};

export const isAccountForm = (form) => form.id in forms;

/** Sends a form on this page. Errors are shown inside the form's panel; returns true when the page must be drawn again. */
export async function accountSubmit(form, toast) {
  const button = form.querySelector('button[type="submit"]');
  const error = form.querySelector('.form-error') ?? form.parentElement.querySelector('.form-error');
  button.disabled = true;
  error.hidden = true;
  try {
    return (await forms[form.id](Object.fromEntries(new FormData(form)), toast)) !== false;
  } catch (err) {
    error.textContent = err.message.replace(/ \(\d+\)$/, '');
    error.hidden = false;
    button.disabled = false;
    return false;
  }
}
