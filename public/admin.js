const $ = (id) => document.getElementById(id);
const form = $('form');
const dishesBox = $('dishes');
const errorEl = $('error');
let shops = [];
let editingId = null;

function el(tag, props = {}, ...children) {
  const n = document.createElement(tag);
  Object.assign(n, props);
  for (const c of children) n.append(c);
  return n;
}

async function api(url, opts = {}) {
  const r = await fetch(url, {
    ...opts,
    headers: { 'Content-Type': 'application/json' },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `Request failed (${r.status})`);
  return data;
}

function addDishRow(d = {}) {
  const name = el('input', { placeholder: 'Dish name', maxLength: 120, value: d.name || '' });
  const desc = el('input', { placeholder: 'Short description', maxLength: 500, value: d.description || '' });
  const price = el('input', { placeholder: 'Price', maxLength: 30, value: d.price || '' });
  const rm = el('button', { type: 'button', className: 'icon-btn', textContent: '✕', title: 'Remove dish', ariaLabel: 'Remove dish' });
  const row = el('div', { className: 'dish-edit' }, name, desc, price, rm);
  rm.addEventListener('click', () => row.remove());
  dishesBox.append(row);
}

function resetForm() {
  editingId = null;
  form.reset();
  dishesBox.replaceChildren();
  addDishRow();
  $('form-title').textContent = 'Add a shop';
  $('save').textContent = 'Save shop';
  $('cancel').hidden = true;
  errorEl.textContent = '';
}

function startEdit(s) {
  editingId = s.id;
  $('name').value = s.name;
  $('country').value = s.country;
  $('city').value = s.city;
  $('address').value = s.address;
  $('area').value = s.area || '';
  $('lat').value = s.lat ?? '';
  $('lng').value = s.lng ?? '';
  $('description').value = s.description;
  dishesBox.replaceChildren();
  (s.dishes.length ? s.dishes : [{}]).forEach(addDishRow);
  $('form-title').textContent = `Edit: ${s.name}`;
  $('save').textContent = 'Update shop';
  $('cancel').hidden = false;
  errorEl.textContent = '';
  form.scrollIntoView({ behavior: 'smooth' });
}

function refreshSuggestions() {
  const countries = [...new Set(shops.map((s) => s.country))];
  const cities = [...new Set(shops.map((s) => s.city))];
  const areas = [...new Set(shops.map((s) => s.area).filter(Boolean))].sort();
  $('countries').replaceChildren(...countries.map((v) => el('option', { value: v })));
  $('cities').replaceChildren(...cities.map((v) => el('option', { value: v })));
  $('areas').replaceChildren(...areas.map((v) => el('option', { value: v })));
}

let toastTimer;
function toast(msg) {
  const t = $('toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove('show'), 2600);
}

function renderList() {
  $('count').textContent = shops.length;
  const list = $('list');
  list.replaceChildren();
  if (!shops.length) list.append(el('div', { className: 'empty', textContent: 'No shops yet. Add the first one using the form.' }));
  for (const s of shops) {
    const edit = el('button', { className: 'small', textContent: 'Edit' });
    const del = el('button', { className: 'small danger', textContent: 'Delete' });
    edit.addEventListener('click', () => startEdit(s));
    // Two-step delete: first click arms the button, second click (within 3s) confirms.
    let armTimer;
    del.addEventListener('click', async () => {
      if (!del.classList.contains('confirm')) {
        del.classList.add('confirm');
        del.textContent = 'Confirm delete';
        armTimer = setTimeout(() => {
          del.classList.remove('confirm');
          del.textContent = 'Delete';
        }, 3000);
        return;
      }
      clearTimeout(armTimer);
      del.disabled = true;
      try {
        await api(`/api/admin/shops/${s.id}`, { method: 'DELETE' });
        if (editingId === s.id) resetForm();
        await load();
        toast(`Deleted "${s.name}"`);
      } catch (e) {
        del.disabled = false;
        toast(e.message);
      }
    });
    const place = [`${s.city}, ${s.country}`, s.area, s.address && s.address !== s.area ? s.address : ''].filter(Boolean).join(' · ');
    const chips = el('div', { className: 'chips' });
    if (s.dishes.length) for (const d of s.dishes) chips.append(el('span', { className: 'chip', textContent: d.name }));
    else chips.append(el('span', { className: 'chip', textContent: 'No dishes' }));
    list.append(
      el('article', { className: 'card item' },
        el('div', { className: 'item-top' },
          el('div', {}, el('h3', { textContent: s.name }), el('div', { className: 'meta', textContent: place })),
          el('div', { className: 'actions' }, edit, del),
        ),
        chips,
      ),
    );
  }
}

async function load() {
  shops = await api('/api/admin/shops');
  refreshSuggestions();
  renderList();
}

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  errorEl.textContent = '';
  const body = {
    name: $('name').value,
    country: $('country').value,
    city: $('city').value,
    address: $('address').value,
    area: $('area').value,
    lat: $('lat').value,
    lng: $('lng').value,
    description: $('description').value,
    dishes: [...dishesBox.children].map((row) => {
      const [name, description, price] = row.querySelectorAll('input');
      return { name: name.value, description: description.value, price: price.value };
    }),
  };
  $('save').disabled = true;
  try {
    const wasEdit = editingId != null;
    if (wasEdit) await api(`/api/admin/shops/${editingId}`, { method: 'PUT', body });
    else await api('/api/admin/shops', { method: 'POST', body });
    resetForm();
    await load();
    toast(wasEdit ? 'Shop updated' : 'Shop added');
  } catch (err) {
    errorEl.textContent = err.message;
  } finally {
    $('save').disabled = false;
  }
});

$('add-dish').addEventListener('click', () => addDishRow());
$('cancel').addEventListener('click', resetForm);

resetForm();
load().catch((e) => (errorEl.textContent = e.message));
