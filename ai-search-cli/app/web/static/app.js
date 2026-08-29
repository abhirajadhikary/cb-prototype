'use strict';

const form       = document.getElementById('search-form');
const input      = document.getElementById('query-input');
const submitBtn  = document.getElementById('submit-btn');
const btnLabel   = submitBtn.querySelector('.btn-label');
const btnSpinner = submitBtn.querySelector('.btn-spinner');
const results    = document.getElementById('results-area');
const cardTpl    = document.getElementById('card-tpl');

// ── Helpers ──────────────────────────────────────────────────────────────────

function esc(s) {
  if (s == null) return '';
  return String(s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

function setLoading(on) {
  submitBtn.disabled = on;
  input.disabled     = on;
  btnLabel.hidden    = on;
  btnSpinner.hidden  = !on;
}

function clear() { results.innerHTML = ''; }

function skeleton() {
  const g = document.createElement('div');
  g.className = 'skeleton-grid';
  g.innerHTML = Array.from({ length: 4 }, () => `
    <div class="skeleton-card">
      <div class="skeleton-line skeleton-line--short"></div>
      <div class="skeleton-line skeleton-line--wide"></div>
      <div class="skeleton-line skeleton-line--tall"></div>
      <div class="skeleton-line skeleton-line--mid"></div>
      <div class="skeleton-line skeleton-line--short"></div>
    </div>`).join('');
  results.appendChild(g);
}

// ── Format price ─────────────────────────────────────────────────────────────

function formatPrice(price, currency) {
  if (price == null) return '';
  const sym = currency
    ? ({ INR: '₹', USD: '$', EUR: '€', GBP: '£' }[currency.toUpperCase()] || currency + ' ')
    : '';
  return sym + Number(price).toLocaleString('en-IN');
}

// ── Build one product card ────────────────────────────────────────────────────

function makeCard(item) {
  const node = cardTpl.content.cloneNode(true);
  const card = node.querySelector('.product-card');

  card.querySelector('.card__title').textContent = item.title || '(untitled)';
  card.querySelector('.card__desc').textContent  = item.snippet || '';

  const priceStr = formatPrice(item.price, item.currency);
  const priceEl  = card.querySelector('.card__price');
  priceEl.textContent = priceStr;

  const link = card.querySelector('.card__link');
  if (item.url) {
    link.href = item.url;
  } else {
    link.classList.add('card__link--no-url');
    link.removeAttribute('href');
    link.textContent = 'No link available';
  }

  return node;
}

// ── Render full response ──────────────────────────────────────────────────────

function render(data) {
  clear();

  if (data.error) {
    const el = document.createElement('div');
    el.className = 'error-banner';
    el.textContent = data.error;
    results.appendChild(el);
    return;
  }

  const fa   = data.final_answer || {};
  const recs = fa.recommendations || [];

  // Meta line: "Found N relevant products."
  const meta = document.createElement('p');
  meta.className = 'results-meta';
  meta.textContent = recs.length
    ? `Found ${recs.length} relevant product${recs.length !== 1 ? 's' : ''}.`
    : 'No products found for this query.';
  results.appendChild(meta);

  // LLM summary (only if there's real content)
  if (fa.summary) {
    const sb = document.createElement('div');
    sb.className = 'summary-block';
    sb.innerHTML = `<p>${esc(fa.summary)}</p>`;

    const reasoning = fa.reasoning || [];
    if (reasoning.length) {
      const det = document.createElement('details');
      det.className = 'summary-block__reasoning';
      det.innerHTML = `
        <summary>Reasoning (${reasoning.length})</summary>
        <ul class="reasoning-list">
          ${reasoning.map(r => `<li>${esc(r)}</li>`).join('')}
        </ul>`;
      sb.appendChild(det);
    }
    results.appendChild(sb);
  }

  // Card grid
  if (recs.length) {
    const grid = document.createElement('div');
    grid.className = 'card-grid';
    recs.forEach(item => grid.appendChild(makeCard(item)));
    results.appendChild(grid);
  }

  // Non-fatal provider warnings (collapsed)
  const errors = data.errors || [];
  if (errors.length) {
    const det = document.createElement('details');
    det.className = 'warnings-block';
    det.innerHTML = `
      <summary>Provider warnings (${errors.length})</summary>
      <ul class="warnings-list">
        ${errors.map(e => `<li>${esc(e)}</li>`).join('')}
      </ul>`;
    results.appendChild(det);
  }

  results.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// ── Form submit ───────────────────────────────────────────────────────────────

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  const query = input.value.trim();
  if (!query) { input.focus(); return; }

  const noCache = document.getElementById('opt-no-cache').checked;
  const noStore = document.getElementById('opt-no-store').checked;

  setLoading(true);
  clear();
  skeleton();

  try {
    const res  = await fetch('/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, no_cache: noCache, no_store: noStore }),
    });
    const data = await res.json();
    render(data);
  } catch (err) {
    clear();
    const el = document.createElement('div');
    el.className = 'error-banner';
    el.textContent = 'Network error: ' + err.message;
    results.appendChild(el);
  } finally {
    setLoading(false);
  }
});

input.addEventListener('keydown', e => { if (e.key === 'Enter') form.requestSubmit(); });
