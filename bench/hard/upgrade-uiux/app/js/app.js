if (localStorage.getItem('ov_theme') === 'dark') document.documentElement.dataset.theme = 'dark';

const Store = {
  get(key, fallback) {
    try { const v = localStorage.getItem(key); return v === null ? fallback : JSON.parse(v); }
    catch (e) { return fallback; }
  },
  set(key, value) { localStorage.setItem(key, JSON.stringify(value)); }
};

function currentUser() { return Store.get('ov_user', null); }

function requireUser() {
  const user = currentUser();
  if (!user) { location.replace('index.html'); return null; }
  return user;
}

function mountHeader(user) {
  const email = document.getElementById('account-email');
  if (email) email.textContent = user.email;
  const out = document.getElementById('sign-out');
  if (out) out.addEventListener('click', () => {
    localStorage.removeItem('ov_user');
    location.href = 'index.html';
  });
}

function toast(message) {
  const box = document.getElementById('toasts');
  if (!box) return;
  const t = document.createElement('div');
  t.className = 'toast';
  t.textContent = message;
  box.appendChild(t);
  setTimeout(() => t.remove(), 4000);
}

function money(cents) {
  return '$' + (cents / 100).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function longDate(d) {
  const hh = String(d.getHours()).padStart(2, '0');
  const mm = String(d.getMinutes()).padStart(2, '0');
  return `${MONTHS[d.getMonth()]} ${d.getDate()}, ${d.getFullYear()}, ${hh}:${mm}`;
}

function listDate(d) {
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const day = new Date(d); day.setHours(0, 0, 0, 0);
  const days = Math.round((today - day) / 864e5);
  if (days === 0) return 'Today';
  if (days === 1) return 'Yesterday';
  if (days < 7) return `${days} days ago`;
  if (days < 30) return `${MONTHS[d.getMonth()]} ${d.getDate()}`;
  return `${d.getMonth() + 1}/${d.getDate()}/${d.getFullYear()}`;
}

function orderTotals(order) {
  const subtotal = order.items.reduce((s, [sku, qty]) => s + PRODUCTS[sku].price * qty, 0);
  const shipping = SHIPPING[order.ship].price;
  const tax = Math.round(subtotal * TAX_RATE);
  return { subtotal, shipping, tax, total: subtotal + shipping + tax };
}

function placedDate(order) {
  if (order.placedAt) return new Date(order.placedAt);
  const d = new Date(Date.now() - order.daysAgo * 864e5);
  const [h, m] = order.time.split(':').map(Number);
  d.setHours(h, m, 0, 0);
  return d;
}

function allOrders() {
  const overrides = Store.get('ov_status', {});
  const created = Store.get('ov_created', []);
  return created.concat(ORDERS).map(o => {
    const t = orderTotals(o);
    return Object.assign({}, o, {
      status: overrides[o.id] || o.status,
      placed: placedDate(o),
      totalCents: t.total,
      total: t.total / 100
    });
  });
}

function setStatus(id, status) {
  const overrides = Store.get('ov_status', {});
  overrides[id] = status;
  Store.set('ov_status', overrides);
}

const STATUS_LABEL = { pending: 'Pending', paid: 'Paid', shipped: 'Shipped', cancelled: 'Cancelled' };

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
