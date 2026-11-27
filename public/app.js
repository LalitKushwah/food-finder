const $ = (id) => document.getElementById(id);
const locateBtn = $('locate');
const statusEl = $('status');
const headingEl = $('heading');
const results = $('results');
const searchInput = $('search');
const viewList = $('view-list');
const viewArea = $('view-area');
const quickEl = $('quick');
let userPos = null;
let loadSeq = 0;
let currentShops = []; // shops of the selected city, before search filtering
let groupByArea = false; // layout: false = flat list, true = sections per area
let shownKey = ''; // which country/city currentShops belongs to

const SVG_NS = 'http://www.w3.org/2000/svg';
const ICONS = {
  pin: 'M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11zM12 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',
  nav: 'M3 11l18-8-8 18-2-8-8-2z',
  search: 'M21 21l-4.3-4.3M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15z',
  chevron: 'M6 9l6 6 6-6',
};

function icon(name) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('aria-hidden', 'true');
  const p = document.createElementNS(SVG_NS, 'path');
  p.setAttribute('d', ICONS[name]);
  svg.append(p);
  return svg;
}

function el(tag, props = {}, ...children) {
  const n = document.createElement(tag);
  Object.assign(n, props);
  for (const c of children) n.append(c);
  return n;
}

async function api(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'Request failed');
  return r.json();
}

function setStatus(msg, isError = false) {
  statusEl.textContent = msg;
  statusEl.classList.toggle('err', isError);
}

// Searchable dropdown: type to filter, arrow keys + Enter to pick, Escape to dismiss.
class Combo {
  constructor(root, { id, placeholder, onChange }) {
    this.onChange = onChange;
    this.id = id;
    this.options = [];
    this.items = [];
    this.value = '';
    this.active = -1;
    this.isOpen = false;

    this.input = el('input', { id, className: 'combo-input', type: 'text', placeholder, autocomplete: 'off', spellcheck: false });
    this.input.setAttribute('role', 'combobox');
    this.input.setAttribute('aria-autocomplete', 'list');
    this.input.setAttribute('aria-expanded', 'false');
    this.input.setAttribute('aria-controls', `${id}-list`);
    this.list = el('ul', { id: `${id}-list`, className: 'combo-list', hidden: true });
    this.list.setAttribute('role', 'listbox');
    const chev = icon('chevron');
    chev.classList.add('combo-chev');
    root.classList.add('combo');
    root.append(this.input, chev, this.list);

    this.input.addEventListener('focus', () => {
      this.input.select();
      this.show('');
    });
    this.input.addEventListener('click', () => {
      if (!this.isOpen) this.show('');
    });
    this.input.addEventListener('input', () => this.show(this.input.value));
    this.input.addEventListener('keydown', (e) => this.onKey(e));
    this.input.addEventListener('blur', () => this.close());
    // mousedown (not click) so the input keeps focus and blur doesn't close the list first
    this.list.addEventListener('mousedown', (e) => {
      e.preventDefault();
      const li = e.target.closest('li[data-index]');
      if (li) this.choose(this.items[Number(li.dataset.index)]);
    });
  }

  set disabled(v) {
    this.input.disabled = v;
  }

  setOptions(options) {
    this.options = options;
    this.setValue('');
  }

  setValue(v) {
    this.value = v;
    this.input.value = v;
  }

  show(query) {
    const q = query.trim().toLowerCase();
    this.items = q ? this.options.filter((o) => o.toLowerCase().includes(q)) : this.options;
    this.active = this.items.length ? Math.max(0, q ? 0 : this.items.indexOf(this.value)) : -1;
    this.isOpen = true;
    this.list.hidden = false;
    this.input.setAttribute('aria-expanded', 'true');
    this.render();
  }

  render() {
    if (!this.items.length) {
      this.list.replaceChildren(el('li', { className: 'combo-empty', textContent: this.options.length ? 'No matches' : 'No options available' }));
      this.input.removeAttribute('aria-activedescendant');
      return;
    }
    this.list.replaceChildren(
      ...this.items.map((o, i) => {
        const li = el('li', { id: `${this.id}-opt-${i}`, className: i === this.active ? 'active' : '', textContent: o });
        li.dataset.index = i;
        li.setAttribute('role', 'option');
        li.setAttribute('aria-selected', String(o === this.value));
        return li;
      }),
    );
    const act = this.list.children[this.active];
    this.input.setAttribute('aria-activedescendant', act.id);
    act.scrollIntoView({ block: 'nearest' });
  }

  close() {
    this.isOpen = false;
    this.list.hidden = true;
    this.input.value = this.value; // discard half-typed text
    this.input.setAttribute('aria-expanded', 'false');
    this.input.removeAttribute('aria-activedescendant');
  }

  choose(o) {
    if (o === undefined) return;
    const changed = o !== this.value;
    this.setValue(o);
    this.close();
    if (changed) this.onChange(o);
  }

  onKey(e) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!this.isOpen) return this.show('');
      if (!this.items.length) return;
      this.active = (this.active + (e.key === 'ArrowDown' ? 1 : -1) + this.items.length) % this.items.length;
      this.render();
    } else if (e.key === 'Enter' && this.isOpen && this.active >= 0) {
      e.preventDefault();
      this.choose(this.items[this.active]);
    } else if (e.key === 'Escape' && this.isOpen) {
      e.preventDefault();
      this.close();
    }
  }
}

// Set once the visitor picks something themselves, so automatic defaults never override their choice.
let userChose = false;

const countryCombo = new Combo($('country-combo'), {
  id: 'country',
  placeholder: 'Select country…',
  onChange: async () => {
    userChose = true;
    // Pick the first city automatically so results show right away.
    if (await onCountryChange()) await applySelection(countryCombo.value, null);
  },
});
const cityCombo = new Combo($('city-combo'), {
  id: 'city',
  placeholder: 'Select city…',
  onChange: () => {
    userChose = true;
    locateBtn.disabled = false;
    loadShops();
  },
});
cityCombo.disabled = true;

function mapLink(s) {
  const q = s.lat != null ? `${s.lat},${s.lng}` : `${s.name} ${s.address || s.area} ${s.city} ${s.country}`;
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(q)}`;
}

// Opens turn-by-turn directions; starts from the visitor's position when known, else from Maps' "your location".
function directionsLink(s) {
  const dest = s.lat != null ? `${s.lat},${s.lng}` : `${s.name} ${s.address || s.area} ${s.city} ${s.country}`;
  const p = new URLSearchParams({ api: '1', destination: dest, travelmode: 'driving' });
  if (userPos) p.set('origin', `${userPos.lat},${userPos.lng}`);
  return `https://www.google.com/maps/dir/?${p}`;
}

function emptyState(title, text) {
  const box = el('div', { className: 'empty' }, icon('search'), el('strong', { textContent: title }), text);
  results.className = 'grid';
  results.replaceChildren(box);
}

function showSkeleton() {
  results.className = 'grid';
  results.replaceChildren(...Array.from({ length: 4 }, () => el('div', { className: 'card skeleton', ariaHidden: 'true' })));
}

const escapeRe = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const queryTokens = () => searchInput.value.toLowerCase().split(/\s+/).filter(Boolean);

// Text with the search terms wrapped in <mark> (built from DOM nodes, never innerHTML).
function highlight(text, tokens) {
  const frag = document.createDocumentFragment();
  if (!tokens.length) {
    frag.append(text);
    return frag;
  }
  const re = new RegExp(`(${tokens.map(escapeRe).join('|')})`, 'gi');
  text.split(re).forEach((part, i) => frag.append(i % 2 ? el('mark', { textContent: part }) : part));
  return frag;
}

// A shop matches when every search term appears in its name or in one of its dish names.
function matches(s, tokens) {
  const name = s.name.toLowerCase();
  const dishes = s.dishes.map((d) => d.name.toLowerCase());
  return tokens.every((t) => name.includes(t) || dishes.some((d) => d.includes(t)));
}

function renderShop(s, tokens = [], i = 0) {
  const avatar = el('div', { className: 'avatar', textContent: (s.name.match(/[\p{L}\p{N}]/u) || ['?'])[0].toUpperCase() });
  avatar.setAttribute('aria-hidden', 'true');

  const title = el('div', { className: 'card-title' }, el('h3', {}, highlight(s.name, tokens)));
  const place = s.address || s.area;
  if (place) {
    title.append(
      el('a', { className: 'address', href: mapLink(s), target: '_blank', rel: 'noopener noreferrer', title: 'Open in Google Maps' }, icon('pin'), place),
    );
  }
  const head = el('div', { className: 'card-head' }, avatar, title);
  if (s.distanceKm != null) head.append(el('span', { className: 'badge', textContent: `${s.distanceKm} km` }));
  const card = el('article', { className: 'card shop' }, head);
  card.style.setProperty('--i', i);

  if (s.description) card.append(el('p', { className: 'note', textContent: s.description }));

  if (s.dishes.length) {
    const menu = el('ul', { className: 'menu' });
    for (const d of s.dishes) {
      const row = el('div', { className: 'dish-row' }, el('span', { className: 'dish-name' }, highlight(d.name, tokens)));
      if (d.price) row.append(el('span', { className: 'price', textContent: d.price }));
      const li = el('li', { className: tokens.some((t) => d.name.toLowerCase().includes(t)) ? 'hit' : '' }, row);
      if (d.description) li.append(el('div', { className: 'dish-desc', textContent: d.description }));
      menu.append(li);
    }
    card.append(menu);
  }
  card.append(
    el('div', { className: 'card-actions' },
      el('a', { className: 'btn primary small', href: directionsLink(s), target: '_blank', rel: 'noopener noreferrer' }, icon('nav'), 'Directions'),
      el('a', { className: 'btn small', href: mapLink(s), target: '_blank', rel: 'noopener noreferrer' }, icon('pin'), 'View on map'),
    ),
  );
  return card;
}

const OTHER_AREA = 'Other areas';

// Groups shops by area. Areas are ordered nearest-first when we know the visitor's position, otherwise A–Z;
// shops without an area go last. Shop order inside each area is preserved.
function groupShops(shops) {
  const byArea = new Map();
  for (const s of shops) {
    const key = s.area || '';
    if (!byArea.has(key)) byArea.set(key, []);
    byArea.get(key).push(s);
  }
  const nearest = (list) => Math.min(...list.map((s) => s.distanceKm ?? Infinity));
  return [...byArea].sort(([a, la], [b, lb]) => {
    if (!a !== !b) return a ? -1 : 1;
    if (userPos && nearest(la) !== nearest(lb)) return nearest(la) - nearest(lb);
    return a.localeCompare(b);
  });
}

function syncView() {
  viewList.setAttribute('aria-pressed', String(!groupByArea));
  viewArea.setAttribute('aria-pressed', String(groupByArea));
}

// One-tap filters for the dishes that appear at the most shops in this city.
function renderQuick() {
  const counts = new Map();
  for (const s of currentShops) for (const n of new Set(s.dishes.map((d) => d.name.trim()))) counts.set(n, (counts.get(n) || 0) + 1);
  const top = [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 10);
  quickEl.hidden = !top.length;
  quickEl.replaceChildren(
    el('span', { className: 'label', textContent: 'Popular' }),
    ...top.map(([name, n]) => {
      const b = el('button', { type: 'button', className: 'qchip' }, name, el('span', { className: 'n', textContent: n }));
      b.dataset.q = name.toLowerCase();
      b.addEventListener('click', () => {
        searchInput.value = searchInput.value.trim().toLowerCase() === b.dataset.q ? '' : name;
        renderShops();
      });
      return b;
    }),
  );
}

function syncQuick() {
  const cur = searchInput.value.trim().toLowerCase();
  for (const b of quickEl.querySelectorAll('.qchip')) b.setAttribute('aria-pressed', String(b.dataset.q === cur));
}

// Hero numbers describe the whole selected city, independent of the search box.
function updateStats() {
  const stats = $('stats');
  stats.hidden = !currentShops.length;
  quickEl.hidden = !currentShops.length;
  if (!currentShops.length) return;
  renderQuick();
  const dishes = new Set(currentShops.flatMap((s) => s.dishes.map((d) => d.name.toLowerCase())));
  const areas = new Set(currentShops.map((s) => s.area).filter(Boolean));
  $('st-shops').textContent = currentShops.length;
  $('st-areas').textContent = areas.size;
  $('st-dishes').textContent = dishes.size;
}

// Renders currentShops through the search box and the layout toggle, and updates the status line.
function renderShops(animate = false) {
  syncQuick();
  const tokens = queryTokens();
  const total = currentShops.length;
  const order = userPos ? 'nearest first' : 'A–Z';
  if (!total) {
    setStatus('');
    return emptyState('No shops listed here yet', 'Check back soon.');
  }
  const shown = tokens.length ? currentShops.filter((s) => matches(s, tokens)) : currentShops;
  const groups = groupByArea ? groupShops(shown) : [];
  const areas = groupByArea ? ` · ${groups.length} area${groups.length === 1 ? '' : 's'}` : '';
  const plural = total === 1 ? '' : 's';
  if (!tokens.length) setStatus(`${total} shop${plural}${areas} · ${order}`);
  else setStatus(`${shown.length} of ${total} shop${plural} match${areas} · ${order}`);
  if (!shown.length) return emptyState('No matches', 'Try a different shop or dish name.');

  const motion = animate ? ' animate' : '';
  if (!groupByArea) {
    results.className = `grid${motion}`;
    results.replaceChildren(...shown.map((s, i) => renderShop(s, tokens, i)));
    return;
  }
  results.className = `groups${motion}`;
  results.replaceChildren(
    ...groups.map(([area, list]) =>
      el('section', { className: 'group' },
        el('h3', { className: 'group-head' }, area || OTHER_AREA, el('span', { className: 'count', textContent: `${list.length} shop${list.length === 1 ? '' : 's'}` })),
        el('div', { className: 'grid' }, ...list.map((s, i) => renderShop(s, tokens, i))),
      ),
    ),
  );
}

async function loadShops() {
  const country = countryCombo.value;
  const city = cityCombo.value;
  const seq = ++loadSeq;
  if (!country || !city) {
    headingEl.textContent = '';
    setStatus('');
    results.replaceChildren();
    currentShops = [];
    updateStats();
    searchInput.disabled = true;
    viewList.disabled = viewArea.disabled = true;
    return;
  }
  const key = `${country}|${city}`;
  if (key !== shownKey) searchInput.value = ''; // a new city starts with a clean search
  headingEl.textContent = `${city}, ${country}`;
  setStatus('Loading…');
  showSkeleton();
  try {
    const p = new URLSearchParams({ country, city });
    if (userPos) {
      p.set('lat', userPos.lat);
      p.set('lng', userPos.lng);
    }
    const shops = await api(`/api/shops?${p}`);
    if (seq !== loadSeq) return; // a newer selection superseded this request
    shownKey = key;
    currentShops = shops;
    searchInput.disabled = false;
    viewList.disabled = viewArea.disabled = false;
    updateStats();
    renderShops(true);
  } catch (e) {
    if (seq !== loadSeq) return;
    setStatus(e.message, true);
    results.replaceChildren();
  }
}

// Loads the city list for the current country. Returns false if the request failed.
async function onCountryChange() {
  loadSeq++;
  currentShops = [];
  updateStats();
  searchInput.value = '';
  searchInput.disabled = true;
  viewList.disabled = viewArea.disabled = true;
  headingEl.textContent = '';
  setStatus('');
  cityCombo.setOptions([]);
  cityCombo.disabled = true;
  locateBtn.disabled = true;
  if (!countryCombo.value) return emptyState('Choose a country', 'Then pick a city to see its food spots.');
  results.replaceChildren();
  try {
    cityCombo.setOptions(await api(`/api/cities?country=${encodeURIComponent(countryCombo.value)}`));
    cityCombo.disabled = false;
    emptyState('Now choose a city', 'Its famous shops and dishes will appear here.');
    return true;
  } catch (e) {
    setStatus(e.message, true);
    return false;
  }
}

function setView(byArea) {
  groupByArea = byArea;
  try {
    localStorage.setItem('groupByArea', byArea ? '1' : '0');
  } catch (e) {
    /* storage unavailable: the choice just won't persist */
  }
  syncView();
  renderShops();
}
viewList.addEventListener('click', () => setView(false));
viewArea.addEventListener('click', () => setView(true));
try {
  groupByArea = localStorage.getItem('groupByArea') === '1';
} catch (e) {
  groupByArea = false;
}
syncView();

searchInput.addEventListener('input', () => renderShops());
searchInput.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && searchInput.value) {
    searchInput.value = '';
    renderShops();
  }
});

locateBtn.addEventListener('click', () => {
  if (!navigator.geolocation) return setStatus('Location is not supported by this browser.', true);
  setStatus('Getting your location…');
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      userPos = { lat: pos.coords.latitude, lng: pos.coords.longitude };
      loadShops();
    },
    () => setStatus('Could not get your location. Showing shops alphabetically.', true),
    { timeout: 10000 },
  );
});

// Selects a country and city (first city when `city` is null), then loads its shops.
async function applySelection(country, city) {
  // Reload the city list unless it already belongs to this country (e.g. the visitor just picked it).
  const needCities = countryCombo.value !== country || cityCombo.disabled || cityCombo.options.length === 0;
  countryCombo.setValue(country);
  if (needCities && !(await onCountryChange())) return;
  const target = city && cityCombo.options.includes(city) ? city : cityCombo.options[0];
  if (!target) return;
  cityCombo.setValue(target);
  locateBtn.disabled = false;
  await loadShops();
}

// Refine the default using the visitor's location (if they allow it): nearest listed shop wins.
function autoDetect() {
  if (!navigator.geolocation) return;
  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      if (userChose) return;
      const here = { lat: pos.coords.latitude, lng: pos.coords.longitude };
      try {
        const match = await api(`/api/locate?lat=${here.lat}&lng=${here.lng}`);
        if (userChose) return; // visitor picked something while we were detecting
        userPos = here;
        const sameAsNow = match && match.country === countryCombo.value && match.city === cityCombo.value;
        if (match && countryCombo.options.includes(match.country) && !sameAsNow) await applySelection(match.country, match.city);
        else await loadShops(); // keep the selection, but now sorted nearest first
      } catch (e) {
        /* keep the default selection */
      }
    },
    () => {}, // denied or unavailable: keep the default selection
    { timeout: 8000, maximumAge: 600000 },
  );
}

(async () => {
  try {
    const countries = await api('/api/countries');
    countryCombo.setOptions(countries);
    if (!countries.length) return emptyState('No shops yet', 'Shops will appear here once they have been added.');
    // Default immediately (first country and city) so the page is never empty; location refines it afterwards.
    await applySelection(countries[0], null);
    autoDetect();
  } catch (e) {
    setStatus(e.message, true);
  }
})();
