if (currentUser()) location.replace('orders.html');

const form = document.getElementById('signin');

function flash(message) {
  document.querySelectorAll('.flash').forEach(f => f.remove());
  const f = document.createElement('div');
  f.className = 'flash';
  f.textContent = message;
  document.body.appendChild(f);
  setTimeout(() => f.remove(), 1500);
}

form.addEventListener('submit', e => {
  const email = form.email.value.trim();
  const password = form.password.value;
  if (!email || password !== 'demo') {
    e.preventDefault();
    flash('Incorrect email or password.');
    return;
  }
  Store.set('ov_user', { email });
});
