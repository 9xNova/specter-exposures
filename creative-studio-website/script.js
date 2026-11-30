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
const SHEETS_ENDPOINT = 'https://docs.google.com/spreadsheets/d/1FYGTFHC_aL_TAnSD8z2WrLcanOSqFUcSPL0ike7fLgw/edit?usp=sharing';
form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!form.reportValidity()) return;
  if (SHEETS_ENDPOINT.startsWith('PASTE_')) {
    hint.textContent = 'The order form is not connected yet. Set the Google Apps Script Web App URL in script.js.';
    return;
  }
  const submitButton = form.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  submitButton.textContent = 'Sending order…';
  const data = new FormData(form);
  const order = {
    name: data.get('name'),
    service: data.get('service'),
    details: data.get('details'),
    submittedAt: new Date().toISOString()
  };
  try {
    // Apps Script endpoint accepts text/plain to avoid a browser preflight request.
    // no-cors returns an opaque response, so the UI cannot verify sheet-side success.
    await fetch(SHEETS_ENDPOINT, {
      method: 'POST',
      mode: 'no-cors',
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify(order)
    });
    hint.textContent = 'Your order was sent! If you need to discuss details, you can still join our Discord.';
    form.reset();
  } catch (error) {
    hint.textContent = 'Could not send the order. Please try again or contact us on Discord.';
  } finally {
    submitButton.disabled = false;
    submitButton.innerHTML = 'Submit my order <span>↗</span>';
  }
});
