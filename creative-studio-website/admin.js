const cfgReady = window.VANTA_SUPABASE_URL && window.VANTA_SUPABASE_ANON_KEY && !window.VANTA_SUPABASE_URL.startsWith('PASTE_') && !window.VANTA_SUPABASE_ANON_KEY.startsWith('PASTE_');
const loginCard = document.getElementById('loginCard');
const loginForm = document.getElementById('loginForm');
const loginMessage = document.getElementById('loginMessage');
const ordersPanel = document.getElementById('ordersPanel');
const logoutButton = document.getElementById('logoutButton');
const ordersList = document.getElementById('ordersList');
const ordersMessage = document.getElementById('ordersMessage');
let client = null;
let allOrders = [];

if (!cfgReady || !window.supabase?.createClient) {
  loginMessage.textContent = 'Setup needed: add your Supabase Project URL and anon key to supabase-config.js.';
} else {
  client = window.supabase.createClient(window.VANTA_SUPABASE_URL, window.VANTA_SUPABASE_ANON_KEY);
  client.auth.getSession().then(({data}) => setSignedIn(Boolean(data.session)));
  client.auth.onAuthStateChange((_event, session) => setSignedIn(Boolean(session)));
}

function setSignedIn(signedIn) {
  loginCard.classList.toggle('hidden', signedIn);
  ordersPanel.classList.toggle('hidden', !signedIn);
  logoutButton.classList.toggle('hidden', !signedIn);
  if (signedIn) loadOrders();
}

loginForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!client) return;
  const button = loginForm.querySelector('button');
  button.disabled = true;
  loginMessage.textContent = 'Signing in…';
  const {error} = await client.auth.signInWithPassword({
    email: document.getElementById('adminEmail').value.trim(),
    password: document.getElementById('adminPassword').value
  });
  if (error) loginMessage.textContent = 'Sign-in failed. Check your email and password.';
  button.disabled = false;
});

logoutButton.addEventListener('click', async () => { await client.auth.signOut(); });
document.getElementById('refreshButton').addEventListener('click', loadOrders);
document.getElementById('statusFilter').addEventListener('change', renderOrders);

async function loadOrders() {
  if (!client) return;
  ordersList.innerHTML = '<div class="empty-state">Loading orders…</div>';
  const {data, error} = await client.from('orders').select('*').order('created_at', {ascending:false});
  if (error) {
    ordersList.innerHTML = '<div class="empty-state">Could not load orders. Check the Supabase table and admin permissions.</div>';
    ordersMessage.textContent = error.message;
    return;
  }
  allOrders = data || [];
  document.getElementById('totalCount').textContent = allOrders.length;
  document.getElementById('newCount').textContent = allOrders.filter(o => o.status === 'New').length;
  document.getElementById('progressCount').textContent = allOrders.filter(o => o.status === 'In Progress').length;
  document.getElementById('completedCount').textContent = allOrders.filter(o => o.status === 'Completed').length;
  ordersMessage.textContent = '';
  renderOrders();
}

function renderOrders() {
  const filter = document.getElementById('statusFilter').value;
  const orders = allOrders.filter(o => filter === 'All' || o.status === filter);
  if (!orders.length) {
    ordersList.innerHTML = '<div class="empty-state">No orders found.</div>';
    return;
  }
  ordersList.innerHTML = orders.map(order => {
    const date = order.created_at ? new Date(order.created_at).toLocaleString() : 'Date unavailable';
    const statusClass = order.status === 'Completed' ? 'completed' : order.status === 'In Progress' ? 'in-progress' : order.status === 'Declined' ? 'declined' : '';
    return `<article class="order-card"><div class="order-card-top"><div><h3>${escapeHtml(order.name || 'Unnamed customer')}</h3><div class="order-meta">Order #${escapeHtml(String(order.id))} · ${escapeHtml(date)}</div></div><span class="status-pill ${statusClass}">${escapeHtml(order.status || 'New')}</span></div><div class="order-service">${escapeHtml(order.service || 'Service not specified')}</div><div class="order-details">${escapeHtml(order.details || 'No project details provided.')}</div><div class="order-actions"><label for="status-${escapeHtml(String(order.id))}">Update status</label><select id="status-${escapeHtml(String(order.id))}" data-order-id="${escapeHtml(String(order.id))}" class="status-select"><option ${order.status==='New'?'selected':''}>New</option><option ${order.status==='In Progress'?'selected':''}>In Progress</option><option ${order.status==='Completed'?'selected':''}>Completed</option><option ${order.status==='Declined'?'selected':''}>Declined</option></select></div></article>`;
  }).join('');
  ordersList.querySelectorAll('.status-select').forEach(select => select.addEventListener('change', updateStatus));
}

async function updateStatus(event) {
  const select = event.currentTarget;
  select.disabled = true;
  const {error} = await client.from('orders').update({status:select.value}).eq('id', select.dataset.orderId);
  if (error) ordersMessage.textContent = 'Could not update order status: ' + error.message;
  else await loadOrders();
  select.disabled = false;
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
}
