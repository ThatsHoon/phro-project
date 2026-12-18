const user = requireUser();
const PAGE_SIZE = 10;
const state = { status: 'all', q: '', sort: 'newest', page: 1, rows: [] };
let seq = 0;

const $rows = document.getElementById('rows');
const $pager = document.getElementById('pager');
const $q = document.getElementById('q');
const $sort = document.getElementById('sort');
const $chips = document.getElementById('chips');

function fetchOrders(delay) {
  return new Promise(resolve => setTimeout(() => resolve(allOrders()), delay));
}

function applyFilters(all) {
  const q = state.q.trim().toLowerCase();
  let rows = all.filter(o => state.status === 'all' || o.status === state.status);
  if (q) {
    rows = rows.filter(o =>
      o.customer.toLowerCase().includes(q) ||
      o.email.toLowerCase().includes(q) ||
      String(o.id).includes(q.replace('#', '')));
  }
  if (state.sort === 'newest') rows.sort((a, b) => b.placed - a.placed);
  if (state.sort === 'oldest') rows.sort((a, b) => a.placed - b.placed);
  if (state.sort === 'total') rows.sort((a, b) => b.totalCents - a.totalCents);
  return rows;
}

function renderKpis(all) {
  let revenue = 0;
  all.filter(o => o.status !== 'cancelled').forEach(o => { revenue += o.total; });
  document.getElementById('kpi-orders').textContent = all.length;
  document.getElementById('kpi-revenue').textContent = '$' + revenue;
  document.getElementById('kpi-open').textContent = all.filter(o => o.status === 'pending' || o.status === 'paid').length;
}

function render() {
  const rows = state.rows;
  if (!rows.length) {
    $rows.innerHTML = '<tr><td class="empty" colspan="6">No orders match your filters.</td></tr>';
    $pager.hidden = true;
    return;
  }
  const pages = Math.ceil(rows.length / PAGE_SIZE);
  if (state.page > pages) state.page = pages;
  const start = (state.page - 1) * PAGE_SIZE;
  const slice = rows.slice(start, start + PAGE_SIZE);
  $rows.innerHTML = slice.map(o => `
    <tr>
      <td><a class="order-link" href="order.html?id=${o.id}">#${o.id}</a></td>
      <td><span class="cust">${esc(o.customer)}</span><span class="cust-email">${esc(o.email)}</span></td>
      <td>${listDate(o.placed)}</td>
      <td>${o.items.reduce((n, [, qty]) => n + qty, 0)}</td>
      <td><span class="dot dot-${o.status}"></span></td>
      <td>${money(o.totalCents)}</td>
    </tr>`).join('');
  $pager.hidden = false;
  document.getElementById('pager-info').textContent =
    `Showing ${start + 1}–${start + slice.length} of ${rows.length}`;
  let btns = `<button class="btn" type="button" data-page="${state.page - 1}" ${state.page === 1 ? 'disabled' : ''}>Previous</button>`;
  for (let p = 1; p <= pages; p++) {
    btns += `<button class="btn" type="button" data-page="${p}" ${p === state.page ? 'aria-current="page"' : ''}>${p}</button>`;
  }
  btns += `<button class="btn" type="button" data-page="${state.page + 1}" ${state.page === pages ? 'disabled' : ''}>Next</button>`;
  document.getElementById('pager-btns').innerHTML = btns;
}

function load(delay) {
  const token = ++seq;
  state.rows = [];
  render();
  return fetchOrders(delay).then(all => {
    if (token !== seq) return;
    renderKpis(all);
    state.rows = applyFilters(all);
    render();
  });
}

function showNotice() {
  if (sessionStorage.getItem('ov_notice') || document.querySelector('.notice')) return;
  const n = document.createElement('div');
  n.className = 'notice';
  n.innerHTML = '<p><strong>Holiday shipping:</strong> orders placed after December 20 ship from January 5. Let your customers know before they check out.</p>' +
    '<button class="close" type="button" aria-label="Dismiss">&times;</button>';
  n.querySelector('.close').addEventListener('click', () => {
    sessionStorage.setItem('ov_notice', '1');
    n.remove();
  });
  document.getElementById('main').prepend(n);
}

function syncChips() {
  $chips.querySelectorAll('.chip').forEach(c => c.setAttribute('aria-pressed', String(c.dataset.status === state.status)));
}

function init() {
  state.status = 'all';
  state.q = '';
  state.sort = 'newest';
  state.page = 1;
  $q.value = '';
  $sort.value = 'newest';
  syncChips();
  load(1200).then(() => setTimeout(showNotice, 600));
}

if (user) {
  mountHeader(user);

  $chips.addEventListener('click', e => {
    const chip = e.target.closest('.chip');
    if (!chip) return;
    state.status = chip.dataset.status;
    state.page = 1;
    syncChips();
    load(700);
  });

  let typing;
  $q.addEventListener('input', () => {
    clearTimeout(typing);
    typing = setTimeout(() => { state.q = $q.value; state.page = 1; load(700); }, 250);
  });

  $sort.addEventListener('change', () => { state.sort = $sort.value; state.page = 1; load(500); });

  document.getElementById('pager-btns').addEventListener('click', e => {
    const b = e.target.closest('button[data-page]');
    if (!b || b.disabled) return;
    state.page = Number(b.dataset.page);
    render();
  });

  document.getElementById('refresh').addEventListener('click', () => load(900));
  document.getElementById('export').addEventListener('click', () => {
    toast('Export started. We will email the CSV to ' + user.email + '.');
  });

  if (new URLSearchParams(location.search).has('email')) {
    toast(`Welcome back, ${user.firstName}!`);
  }

  window.addEventListener('pageshow', init);
}

const $overlay = document.getElementById('checkout');
const $coForm = document.getElementById('checkout-form');
const $coCustomer = document.getElementById('co-customer');
const $coProduct = document.getElementById('co-product');
const $coQty = document.getElementById('co-qty');

$coCustomer.innerHTML = ORDERS.map(o => o.customer).filter((c, i, a) => a.indexOf(c) === i).sort()
  .map(c => `<option>${esc(c)}</option>`).join('');
$coProduct.innerHTML = Object.entries(PRODUCTS)
  .map(([sku, p]) => `<option value="${sku}">${esc(p.name)} · ${money(p.price)}</option>`).join('');

function draftOrder() {
  const ship = $coForm.querySelector('input[name="co-ship"]:checked').value;
  const qty = Math.max(1, Math.min(99, parseInt($coQty.value, 10) || 1));
  return { items: [[$coProduct.value, qty]], ship };
}

function updateSummary() {
  const t = orderTotals(draftOrder());
  document.getElementById('co-sub').textContent = money(t.subtotal);
  document.getElementById('co-ship').textContent = money(t.shipping);
  document.getElementById('co-tax').textContent = money(t.tax);
  document.getElementById('co-total').textContent = money(t.total);
}

function openCheckout() {
  $coForm.reset();
  updateSummary();
  $overlay.classList.add('open');
}

function closeCheckout() { $overlay.classList.remove('open'); }

document.getElementById('new-order').addEventListener('click', openCheckout);
document.getElementById('checkout-close').addEventListener('click', closeCheckout);
document.getElementById('checkout-cancel').addEventListener('click', closeCheckout);
$overlay.addEventListener('click', e => { if (e.target === $overlay) closeCheckout(); });
$coForm.addEventListener('input', updateSummary);
$coForm.addEventListener('change', updateSummary);

$coForm.addEventListener('submit', e => {
  e.preventDefault();
  const draft = draftOrder();
  const name = $coCustomer.value;
  setTimeout(() => {
    const source = ORDERS.find(o => o.customer === name);
    const created = Store.get('ov_created', []);
    const id = Math.max(...allOrders().map(o => o.id)) + 1;
    created.unshift({
      id, customer: name, email: source.email, phone: source.phone, address: source.address,
      items: draft.items, ship: draft.ship, status: 'pending', placedAt: new Date().toISOString(), note: ''
    });
    Store.set('ov_created', created);
    closeCheckout();
    toast(`Order #${id} placed for ${name}.`);
    load(400);
  }, 1500);
});
