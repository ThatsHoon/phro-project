const user = requireUser();
const form = document.getElementById('settings-form');
const msg = document.getElementById('form-msg');
const sw = document.getElementById('theme-switch');
const fields = { name: 'pf-name', email: 'pf-email', phone: 'pf-phone', store: 'pf-store' };
const notify = { daily: 'nt-daily', cancel: 'nt-cancel', stock: 'nt-stock' };

function fill() {
  const profile = Store.get('ov_profile', {
    name: 'Jordan Avery', email: user.email, phone: '+1 415 555 0136', store: 'Kettle & Pour Coffee'
  });
  Object.entries(fields).forEach(([k, id]) => { document.getElementById(id).value = profile[k] || ''; });
  const prefs = Store.get('ov_notify', { daily: true, cancel: true, stock: false });
  Object.entries(notify).forEach(([k, id]) => { document.getElementById(id).checked = !!prefs[k]; });
  sw.classList.toggle('on', document.documentElement.dataset.theme === 'dark');
}

sw.addEventListener('click', () => {
  const dark = document.documentElement.dataset.theme !== 'dark';
  if (dark) document.documentElement.dataset.theme = 'dark';
  else delete document.documentElement.dataset.theme;
  localStorage.setItem('ov_theme', dark ? 'dark' : 'light');
  sw.classList.toggle('on', dark);
});

form.addEventListener('submit', e => {
  e.preventDefault();
  msg.textContent = '';
  const values = {};
  Object.entries(fields).forEach(([k, id]) => { values[k] = document.getElementById(id).value.trim(); });
  const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(values.email);
  const phoneOk = /^\+?[0-9 ()-]{7,}$/.test(values.phone);
  if (!values.name || !emailOk || !phoneOk) {
    msg.textContent = 'Something went wrong. Please check the form and try again.';
    return;
  }
  Store.set('ov_profile', values);
  const prefs = {};
  Object.entries(notify).forEach(([k, id]) => { prefs[k] = document.getElementById(id).checked; });
  Store.set('ov_notify', prefs);
  toast('Settings saved.');
});

if (user) {
  mountHeader(user);
  fill();
}
