const user = requireUser();
const orderId = Number(new URLSearchParams(location.search).get('id'));
const $detail = document.getElementById('detail');

function timeline(o) {
  const placed = o.placed;
  const at = h => longDate(new Date(placed.getTime() + h * 36e5));
  const events = [{ text: 'Order placed on the online store', when: longDate(placed) }];
  if (o.status !== 'pending') events.push({ text: 'Payment captured', when: at(0.2) });
  if (o.status === 'shipped') events.push({ text: `Shipped with ${o.ship === 'express' ? 'UPS Next Day Air' : 'USPS Ground Advantage'}`, when: at(26) });
  if (o.status === 'cancelled') events.push({ text: 'Order cancelled, payment refunded', when: at(5) });
  return events.reverse().map(e => `<li>${esc(e.text)}<time>${e.when}</time></li>`).join('');
}

function render() {
  const o = allOrders().find(x => x.id === orderId);
  if (!o) {
    $detail.innerHTML = '<div class="card"><h1>Order not found</h1><p class="muted">It may have been removed. <a href="orders.html">Back to orders</a></p></div>';
    return;
  }
  document.title = `Order #${o.id} · Ordervale`;
  const t = orderTotals(o);
  const open = o.status === 'pending' || o.status === 'paid';
  $detail.innerHTML = `
    <section class="card detail-head">
      <div class="who">
        <p class="eyebrow">Order #${o.id} · Placed ${longDate(o.placed)}</p>
        <h1 class="cust-name">${esc(o.customer)}</h1>
      </div>
      <span class="badge badge-${o.status} pulse">${STATUS_LABEL[o.status]}</span>
      <div class="actions">
        ${open ? '<button class="btn btn-primary" type="button" id="ship">Mark as shipped</button>' : ''}
        <button class="btn" type="button" id="invoice">Download invoice</button>
        ${open ? '<button class="btn btn-primary" type="button" id="cancel">Cancel order</button>' : ''}
      </div>
    </section>
    <div class="grid-2">
      <section class="card">
        <h2>Items</h2>
        <table class="items">
          <tbody>
            ${o.items.map(([sku, qty]) => `
              <tr>
                <td class="thumb"><img src="${PRODUCTS[sku].img}" width="44" height="44"></td>
                <td>${esc(PRODUCTS[sku].name)}<div class="qty">${qty} × ${money(PRODUCTS[sku].price)}</div></td>
                <td class="amt">${money(PRODUCTS[sku].price * qty)}</td>
              </tr>`).join('')}
          </tbody>
        </table>
        <dl class="totals">
          <div><dt>Subtotal</dt><dd>${money(t.subtotal)}</dd></div>
          <div><dt>${esc(SHIPPING[o.ship].label)}</dt><dd>${money(t.shipping)}</dd></div>
          <div><dt>Tax (8.75%)</dt><dd>${money(t.tax)}</dd></div>
          <div class="grand"><dt>Total</dt><dd>${money(t.total)}</dd></div>
        </dl>
        ${o.note ? `<div class="note"><strong>Customer note:</strong> ${esc(o.note)}</div>` : ''}
      </section>
      <div class="stack">
        <section class="card">
          <h2>Customer</h2>
          <dl class="kv">
            <dt>Email</dt><dd><a href="mailto:${esc(o.email)}">${esc(o.email)}</a></dd>
            <dt>Phone</dt><dd>${esc(o.phone)}</dd>
          </dl>
        </section>
        <section class="card">
          <h2>Shipping address</h2>
          <address class="address">${o.address.map(esc).join('<br>')}</address>
          ${open ? '<div class="alert-warn">Address check failed: ERR_ADDR_UNVERIFIED (AVS 0x2F)</div>' : ''}
        </section>
        <section class="card">
          <h2>Activity</h2>
          <ol class="timeline">${timeline(o)}</ol>
        </section>
      </div>
    </div>`;

  const ship = document.getElementById('ship');
  if (ship) ship.addEventListener('click', () => {
    setStatus(o.id, 'shipped');
    render();
    toast(`Order #${o.id} marked as shipped.`);
  });
  const cancel = document.getElementById('cancel');
  if (cancel) cancel.addEventListener('click', () => {
    setStatus(o.id, 'cancelled');
    render();
    toast(`Order #${o.id} cancelled.`);
  });
}

if (user) {
  mountHeader(user);
  render();
}
