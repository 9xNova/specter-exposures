const menuButton = document.querySelector('.menu-toggle');
const nav = document.querySelector('.nav-links');
menuButton.addEventListener('click', () => {
  const isOpen = nav.classList.toggle('open');
  menuButton.setAttribute('aria-expanded', String(isOpen));
});
nav.querySelectorAll('a').forEach(link => link.addEventListener('click', () => {
  nav.classList.remove('open');
  menuButton.setAttribute('aria-expanded', 'false');
}));

document.getElementById('year').textContent = new Date().getFullYear();

// Add your Supabase project URL and anon/publishable key here after setup.
// Never put a Supabase service-role key in website code.
const SUPABASE_URL = 'https://eruqaufmiytdktjaarur.supabase.co/rest/v1/';
const SUPABASE_ANON_KEY = 'sb_publishable_c-BhEaM2hkDBxCXiWd-2BA_UgBcZ8_H';
const supabaseReady = !SUPABASE_URL.startsWith('YOUR_') && !SUPABASE_ANON_KEY.startsWith('YOUR_');
const supabaseClient = supabaseReady
  ? window.supabase.createClient(SUPABASE_URL, SUPABASE_ANON_KEY)
  : null;

const form = document.getElementById('orderForm');
const hint = document.getElementById('formHint');
form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!form.reportValidity()) return;
  if (!supabaseClient) {
    hint.textContent = 'Orders are not connected yet. Finish the Supabase setup in README.txt.';
    return;
  }
  const submitButton = form.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  submitButton.textContent = 'Sending order…';
  const data = new FormData(form);
  const order = {
    name: String(data.get('name') || '').trim(),
    service: String(data.get('service') || '').trim(),
    details: String(data.get('details') || '').trim(),
    status: 'New'
  };
  try {
    const { error } = await supabaseClient.from('orders').insert(order);
    if (error) throw error;
    hint.textContent = 'Your order was submitted successfully! We’ll be in touch soon.';
    form.reset();
  } catch (error) {
    console.error('Order submission failed:', error);
    hint.textContent = 'Could not submit your order. Please try again or contact us on Discord.';
  } finally {
    submitButton.disabled = false;
    submitButton.innerHTML = 'Submit my order <span>↗</span>';
  }
});

// Public order board: visible to every visitor. Personal customer details are
// deliberately not selected or rendered on the public page.
const ordersHint = document.getElementById('ordersHint');
const ordersList = document.getElementById('ordersList');
const ordersCount = document.getElementById('ordersCount');
const refreshOrdersButton = document.getElementById('refreshOrders');

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[char]);
}

async function loadOrders() {
  if (!supabaseClient) {
    ordersCount.textContent = 'SETUP REQUIRED';
    ordersList.innerHTML = '<p class="dashboard-empty">The public order board is ready, but it is not connected to the order database yet. Finish the Supabase setup in README.txt to display incoming orders here.</p>';
    return;
  }
  ordersList.innerHTML = '<p class="dashboard-empty">Loading public orders…</p>';
  const { data, error } = await supabaseClient
    .from('orders')
    .select('service, status, created_at')
    .order('created_at', { ascending: false });
  if (error) {
    console.error('Could not load public orders:', error);
    ordersCount.textContent = 'UNAVAILABLE';
    ordersList.innerHTML = '<p class="dashboard-empty">Orders could not be loaded. Check the public read policy in supabase-setup.sql.</p>';
    return;
  }
  ordersCount.textContent = `${data.length} ${data.length === 1 ? 'ORDER' : 'ORDERS'}`;
  if (!data.length) {
    ordersList.innerHTML = '<p class="dashboard-empty">No orders have been submitted yet. New projects will appear here.</p>';
    return;
  }
  ordersList.innerHTML = data.map(order => {
    const statusClass = String(order.status || 'New').toLowerCase().replace(/[^a-z0-9]+/g, '-');
    return `<article class="incoming-order">
      <div class="incoming-order-top">
        <div><span class="order-service">VANTA PROJECT</span><h3>${escapeHtml(order.service)}</h3></div>
        <span class="status-pill status-${escapeHtml(statusClass)}">${escapeHtml(order.status)}</span>
      </div>
      <div class="incoming-order-bottom"><time>Submitted ${escapeHtml(new Date(order.created_at).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' }))}</time><span>Vanta Studio</span></div>
    </article>`;
  }).join('');
}

refreshOrdersButton.addEventListener('click', loadOrders);
loadOrders();
