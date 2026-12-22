// Report page: map picking, live AI preview, photo preview.
const $ = (id) => document.getElementById(id);

// ----- Map -----
// If the map library fails to load (offline, CDN down) the rest of the form must still work.
const hasMap = typeof L !== 'undefined';
let map = null, marker = null;
if (hasMap) {
  map = L.map('map').setView(window.CF.center, 13);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, attribution: '© OpenStreetMap'}).addTo(map);
  map.on('click', (e) => setPin(e.latlng.lat, e.latlng.lng));
} else {
  $('map').textContent = 'The map could not be loaded. Please type the address instead.';
  $('map').style.cssText = 'display:grid;place-items:center;text-align:center;color:var(--muted);padding:16px';
}

function setPin(lat, lng, lookup = true) {
  if (hasMap) { if (marker) marker.setLatLng([lat, lng]); else marker = L.marker([lat, lng]).addTo(map); }
  $('lat').value = lat.toFixed(6); $('lng').value = lng.toFixed(6);
  if (lookup) reverseGeocode(lat, lng);
}
async function reverseGeocode(lat, lng) {
  try {  // free OpenStreetMap lookup; if it fails the user can still type the address
    const r = await fetch(`https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${lat}&lon=${lng}`);
    const d = await r.json();
    if (d.display_name && (!$('address').value || $('address').dataset.auto)) {
      $('address').value = d.display_name.split(',').slice(0, 3).join(',').trim();
      $('address').dataset.auto = '1';
    }
  } catch (e) { /* offline or rate-limited: ignore */ }
}
$('address').addEventListener('input', () => delete $('address').dataset.auto);
if ($('lat').value) { setPin(+$('lat').value, +$('lng').value, false); if (hasMap) map.setView([$('lat').value, $('lng').value], 16); }

$('locate').addEventListener('click', () => {
  if (!navigator.geolocation) return alert('Your browser does not support location.');
  navigator.geolocation.getCurrentPosition(
    (p) => { setPin(p.coords.latitude, p.coords.longitude); if (hasMap) map.setView([p.coords.latitude, p.coords.longitude], 17); },
    () => alert('Could not get your location. Please click the map instead.'));
});

// ----- Photo preview -----
$('photo').addEventListener('change', (e) => {
  const file = e.target.files[0]; if (!file) return;
  $('preview').src = URL.createObjectURL(file); $('preview').hidden = false;
  $('drop-text').textContent = file.name;
});

// ----- Live AI preview (waits 500 ms after typing stops) -----
let timer;
$('description').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(runPreview, 500); });
async function runPreview() {
  const description = $('description').value;
  const r = await fetch(window.CF.previewUrl, {method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-CSRF-Token': window.CF.csrf}, body: JSON.stringify({description})});
  const d = await r.json();
  $('ai-empty').hidden = d.ready; $('ai-result').hidden = !d.ready;
  if (!d.ready) return;
  $('ai-cat').textContent = d.category; $('ai-conf').textContent = d.confidence + '%';
  $('ai-bar').style.width = d.confidence + '%';
  $('ai-pri').textContent = d.priority; $('ai-pri').className = 'badge p-' + d.priority.toLowerCase();
  $('ai-reasons').innerHTML = '';
  d.reasons.forEach((t) => { const li = document.createElement('li'); li.textContent = t; $('ai-reasons').appendChild(li); });
}
if ($('description').value) runPreview();
