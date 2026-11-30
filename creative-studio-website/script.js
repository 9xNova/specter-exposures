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
const SUPABASE_URL = 'YOUR_SUPABASE_PROJECT_URL';
const SUPABASE_ANON_KEY = 'YOUR_SUPABASE_ANON_KEY';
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

// Orders dashboard: this section is part of the Vanta Studio site and is
// protected by Supabase Auth + database row-level security.
const adminLoginForm = document.getElementById('adminLoginForm');
const adminHint = document.getElementById('adminHint');
const adminPanel = document.getElementById('adminPanel');
const adminLogin = document.getElementById('adminLogin');
const ordersList = document.getElementById('ordersList');
const ordersCount = document.getElementById('ordersCount');
const refreshOrdersButton = document.getElementById('refreshOrders');
const adminSignOutButton = document.getElementById('adminSignOut');

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  })[char]);
}

function showAdminMessage(message) {
  adminHint.textContent = message;
}

async function loadOrders() {
  if (!supabaseClient) return;
  ordersList.innerHTML = '<p class="dashboard-empty">Loading orders…</p>';
  const { data, error } = await supabaseClient
    .from('orders')
    .select('id, name, service, details, status, created_at')
    .order('created_at', { ascending: false });
  if (error) {
    console.error('Could not load orders:', error);
    ordersList.innerHTML = '<p class="dashboard-empty">Could not load orders. Check your admin access and database policies.</p>';
    return;
  }
  ordersCount.textContent = `${data.length} ${data.length === 1 ? 'ORDER' : 'ORDERS'}`;
  if (!data.length) {
    ordersList.innerHTML = '<p class="dashboard-empty">No orders yet. New customer requests will appear here.</p>';
    return;
  }
  ordersList.innerHTML = data.map(order => `
    <article class="incoming-order">
      <div class="incoming-order-top">
        <div><span class="order-service">${escapeHtml(order.service)}</span><h3>${escapeHtml(order.name)}</h3></div>
        <span class="status-pill status-${escapeHtml(order.status).toLowerCase().replace(/[^a-z0-9]+/g, '-')}">${escapeHtml(order.status)}</span>
      </div>
      <p class="incoming-order-details">${escapeHtml(order.details).replace(/\n/g, '<br>')}</p>
      <div class="incoming-order-bottom">
        <time>${escapeHtml(new Date(order.created_at).toLocaleString())}</time>
        <label class="status-control">Status
          <select data-order-id="${escapeHtml(order.id)}" class="order-status-select">
            ${['New', 'In Progress', 'Completed', 'Cancelled'].map(status => `<option ${order.status === status ? 'selected' : ''}>${status}</option>`).join('')}
          </select>
        </label>
      </div>
    </article>`).join('');
  ordersList.querySelectorAll('.order-status-select').forEach(select => {
    select.addEventListener('change', async () => {
      select.disabled = true;
      const { error: updateError } = await supabaseClient
        .from('orders').update({ status: select.value }).eq('id', select.dataset.orderId);
      if (updateError) {
        console.error('Could not update order:', updateError);
        showAdminMessage('Could not update that order status. Check database permissions.');
      } else {
        showAdminMessage('Order status updated.');
        await loadOrders();
      }
      select.disabled = false;
    });
  });
}

async function updateAdminView(session) {
  const signedIn = Boolean(session);
  adminLogin.hidden = signedIn;
  adminPanel.hidden = !signedIn;
  if (signedIn) await loadOrders();
}

if (!supabaseClient) {
  adminLoginForm.addEventListener('submit', event => {
    event.preventDefault();
    showAdminMessage('The Orders tab is not connected yet. Add your Supabase project details in script.js.');
  });
  showAdminMessage('Connect Supabase to enable the private orders dashboard.');
} else {
  supabaseClient.auth.getSession().then(({ data }) => updateAdminView(data.session));
  supabaseClient.auth.onAuthStateChange((_event, session) => updateAdminView(session));
  adminLoginForm.addEventListener('submit', async event => {
    event.preventDefault();
    const email = document.getElementById('adminEmail').value.trim();
    const password = document.getElementById('adminPassword').value;
    const submit = adminLoginForm.querySelector('button[type="submit"]');
    submit.disabled = true;
    showAdminMessage('Signing in…');
    const { error } = await supabaseClient.auth.signInWithPassword({ email, password });
    submit.disabled = false;
    showAdminMessage(error ? 'Sign-in failed. Check your email and password.' : 'Signed in.');
  });
  adminSignOutButton.addEventListener('click', async () => {
    await supabaseClient.auth.signOut();
    showAdminMessage('You have been signed out.');
  });
  refreshOrdersButton.addEventListener('click', loadOrders);
}
