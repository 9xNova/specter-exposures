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

const form = document.getElementById('orderForm');
const hint = document.getElementById('formHint');
const submitButton = form.querySelector('button[type="submit"]');
const configured = window.VANTA_SUPABASE_URL && window.VANTA_SUPABASE_ANON_KEY &&
  !window.VANTA_SUPABASE_URL.startsWith('PASTE_') && !window.VANTA_SUPABASE_ANON_KEY.startsWith('PASTE_');

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!form.reportValidity()) return;
  if (!configured || !window.supabase?.createClient) {
    hint.textContent = 'Orders are not connected yet. Finish the Supabase setup in supabase-config.js.';
    return;
  }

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
    const client = window.supabase.createClient(window.VANTA_SUPABASE_URL, window.VANTA_SUPABASE_ANON_KEY);
    const { error } = await client.from('orders').insert(order);
    if (error) throw error;
    hint.textContent = 'Your order was submitted successfully! Our team will review it soon.';
    form.reset();
  } catch (error) {
    console.error('Order submission failed:', error);
    hint.textContent = 'We could not submit your order. Please try again or contact us on Discord.';
  } finally {
    submitButton.disabled = false;
    submitButton.innerHTML = 'Submit my order <span>↗</span>';
  }
});
