(() => {
  // Free CARTO basemaps key (carto.com/basemaps/apikey). It is public in the page source,
  // so it is restricted to bkraft.fr in the CARTO dashboard.
  const CARTO_KEY = 'cb1_5i6q_1_ef767b53adc23cc285d4361d';
  // Demo-only masking: for a public site, filter in the pipeline instead.
  const PRIVATE_ZONES = [{label: 'Zone privée', lat: 49.27596, lon: 6.20335, radius: 300}];
  const MASK = true;
  const SAMPLE = `49.2759525,6.203354166666666,28/11/2026 18:00,26 Rue Paul Cézanne,Bousse,57310,France
49.22444174660793,6.181351212259109,28/11/2026 19:09,Rue de la Grande Rayée,Hauconcourt,57280,France
49.27599778333333,6.203358050000001,29/11/2026 09:35,26 Rue Paul Cézanne,Bousse,57310,France
49.27835861666667,6.207583883333332,29/11/2026 09:55,47 Rue Claude Monet,Bousse,57310,France
49.27692333333332,6.160639450000001,29/11/2026 12:16,4 Route de Boussange,Richemont,57270,France`;

  const $ = id => document.getElementById('cp-' + id);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const fmt = d => d.toLocaleString('fr-FR', {dateStyle: 'short', timeStyle: 'short'});
  const day = d => d.getFullYear() + '-' + d.getMonth() + '-' + d.getDate();
  const label = k => { const [y, m] = k.split('-'); return new Date(+y, m - 1).toLocaleDateString('fr-FR', {month: 'short', year: 'numeric'}); };

  // Rows per month, injected by Jekyll from _data/carplay/YYYY-MM.csv (see carplay.md)
  const DATA = window.CARPLAY && Object.keys(window.CARPLAY).length ? window.CARPLAY : null;
  const MONTHS = (DATA ? Object.keys(DATA) : ['2026-11']).sort().map(key => ({key})); // no data: demo sample
  const byKey = Object.fromEntries(MONTHS.map(m => [m.key, m]));
  const cache = {};
  let sel = new Set([MONTHS[MONTHS.length - 1].key]);

  function parse(rows) {
    return rows.map(r => {
      const [lat, lon, dt, street, city, zip, country] = r.map(s => String(s).trim());
      const m = (dt || '').match(/(\d+)\/(\d+)\/(\d+)\s+(\d+):(\d+)/);
      if (!m || !isFinite(+lat) || !isFinite(+lon)) return null;
      return {lat: +lat, lon: +lon, d: new Date(+m[3], m[2] - 1, m[1], m[4], m[5]), street, city, zip, country};
    }).filter(Boolean);
  }
  const km = (a, b) => {
    const r = Math.PI / 180, x = Math.sin((b.lat - a.lat) * r / 2) ** 2 +
      Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin((b.lon - a.lon) * r / 2) ** 2;
    return 12742 * Math.asin(Math.sqrt(x));
  };
  const mask = p => {
    if (!MASK) return p;
    const z = PRIVATE_ZONES.find(z => km(p, z) * 1000 <= z.radius);
    return z ? {...p, lat: z.lat, lon: z.lon, street: z.label, masked: true} : p;
  };
  const place = p => p.masked ? p.street + ', ' + p.city : p.street + ', ' + p.city;

  async function get(m) {
    if (!cache[m.key]) {
      const rows = DATA ? DATA[m.key] : SAMPLE.split('\n').map(l => l.split(','));
      cache[m.key] = parse(rows).map(mask);
    }
    return cache[m.key];
  }

  // Map
  const map = L.map('cp-map', {zoomControl: true});
  const dark = matchMedia('(prefers-color-scheme: dark)').matches;
  L.tileLayer(`https://{s}.basemaps.cartocdn.com/${dark ? 'dark_all' : 'light_all'}/{z}/{x}/{y}{r}.png?key=${CARTO_KEY}`,
    {maxZoom: 19, attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, © <a href="https://carto.com/attribution/">CARTO</a>'}).addTo(map);
  const icon = L.divIcon({className: '', html: '<span class="cp-dot"></span>', iconSize: [14, 14]});
  let layers = [];

  function chips() {
    $('chips').innerHTML = [`<button data-k="*" aria-pressed="${sel.size === MONTHS.length}">Tout</button>`]
      .concat(MONTHS.slice().reverse().map(m => `<button data-k="${m.key}" aria-pressed="${sel.has(m.key)}">${label(m.key)}</button>`)).join('');
  }
  $('chips').onclick = e => {
    const b = e.target.closest('button'); if (!b) return;
    const k = b.dataset.k;
    if (k === '*') sel = new Set(sel.size === MONTHS.length ? [MONTHS[MONTHS.length - 1].key] : MONTHS.map(m => m.key));
    else { sel.has(k) ? sel.delete(k) : sel.add(k); if (!sel.size) sel.add(k); }
    render(true);
  };
  ['heat', 'line'].forEach(id => $(id).onclick = e => {
    e.currentTarget.setAttribute('aria-pressed', e.currentTarget.getAttribute('aria-pressed') !== 'true'); render(false);
  });
  const on = id => $(id).getAttribute('aria-pressed') === 'true';

  async function render(refit) {
    chips();
    const pts = (await Promise.all([...sel].map(k => get(byKey[k])))).flat().sort((a, b) => a.d - b.d);
    layers.forEach(l => map.removeLayer(l)); layers = [];
    const mk = pts.map(p => L.marker([p.lat, p.lon], {icon})
      .bindPopup(`<b>${esc(place(p))}</b><br>${esc(p.zip + ' ' + p.city)}<br>${fmt(p.d)}`).addTo(map));
    layers.push(...mk);
    if (on('heat') && pts.length) layers.push(L.heatLayer(pts.map(p => [p.lat, p.lon, 1]), {radius: 28, blur: 22}).addTo(map));
    if (on('line') && pts.length > 1) layers.push(L.polyline(pts.map(p => [p.lat, p.lon]), {color: '#0a84ff', weight: 3, opacity: .6, dashArray: '2 8', lineCap: 'round'}).addTo(map));
    if (refit !== false && pts.length) map.fitBounds(L.latLngBounds(pts.map(p => [p.lat, p.lon])).pad(.3), {maxZoom: 15});

    const places = {}; pts.forEach(p => { const k = place(p); places[k] = (places[k] || 0) + 1; });
    $('kn').textContent = pts.length;
    $('kp').textContent = Object.keys(places).length;
    $('kd').textContent = new Set(pts.map(p => day(p.d))).size;
    $('badge').textContent = pts.length ? `${pts.length} points · ${[...sel].length} période${sel.size > 1 ? 's' : ''}` : 'Aucune donnée';

    const h = Array(24).fill(0), w = Array(7).fill(0);
    pts.forEach(p => { h[p.d.getHours()]++; w[(p.d.getDay() + 6) % 7]++; });
    const bars = (a, id) => { const mx = Math.max(1, ...a); $(id).innerHTML = a.map(v => `<i style="height:${v / mx * 100}%" title="${v}"></i>`).join(''); };
    bars(h, 'hour'); bars(w, 'dow');

    $('top').innerHTML = Object.entries(places).sort((a, b) => b[1] - a[1]).slice(0, 6)
      .map(([k, v]) => `<li><span>${esc(k)}</span><em>${v}</em></li>`).join('') || '<li>Aucune donnée</li>';
    const list = $('list'), rev = pts.map((p, i) => i).reverse();
    list.innerHTML = rev.map(i => `<button data-i="${i}">${esc(place(pts[i]))}<small>${fmt(pts[i].d)}</small></button>`).join('');
    list.onclick = e => { const b = e.target.closest('button'); if (!b) return;
      const i = +b.dataset.i; map.flyTo([pts[i].lat, pts[i].lon], 16); mk[i].openPopup(); };
  }
  render(true);
})();