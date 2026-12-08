CrossPoint.registerPlugin(async (container, api) => {
	const LANGS = {
		uk: 'Українська', en: 'English', pl: 'Polski', de: 'Deutsch', fr: 'Français',
		es: 'Español', it: 'Italiano', cs: 'Čeština', pt: 'Português',
	};
	const BLOCKS = [
		['now', 'Current weather'], ['hourly', 'Next hours'], ['forecast', '3-day forecast'],
		['calendar', 'Month calendar'], ['reading', 'Reading progress'], ['week', 'Week chart'],
		['updated', '"Updated at" line'],
	];
	const ORIENTS = [
		['auto', 'Follow the reader'], ['portrait', 'Portrait'], ['landscape_cw', 'Landscape, turned right'],
		['landscape_ccw', 'Landscape, turned left'], ['portrait_inv', 'Portrait, upside down'],
	];
	const READER_ORIENT = ['portrait', 'landscape_cw', 'portrait_inv', 'landscape_ccw'];
	const configPath = api.dir + '/config.json';
	const $ = (sel) => container.querySelector(sel);
	const b64 = (text) => {
		let s = '';
		for (const c of new TextEncoder().encode(text)) s += String.fromCharCode(c);
		return btoa(s);
	};
	const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
	const options = (list, cur) => list.map(([v, l]) => `<option value="${v}"${v === cur ? ' selected' : ''}>${esc(l)}</option>`).join('');
	const row = (name, control) => `<div class="setting-row"><span class="setting-name">${name}</span><span class="setting-control">${control}</span></div>`;

	async function readJson(path) {
		try {
			const r = await fetch('/download?path=' + encodeURIComponent(path));
			return r.ok ? await r.json() : null;
		} catch {
			return null;
		}
	}

	const cfg = (await readJson(configPath)) || {};
	const blocksOn = new Set((cfg.blocks || BLOCKS.map((b) => b[0]).join(',')).split(',').filter(Boolean));
	if (!cfg.lang) {
		const nav = (navigator.language || 'en').slice(0, 2).toLowerCase();
		cfg.lang = LANGS[nav] ? nav : 'en';
	}

	container.innerHTML = `
		<h2>Sleep Dashboard</h2>
		<p id="sd-status" style="color:var(--muted-color)">Loading…</p>
		<h3>Server</h3>
		${row('Server address', '<input id="sd-server" type="url" placeholder="http://192.168.1.20:8787">')}
		${row('Secret key', '<input id="sd-key" type="password" autocomplete="off">')}
		<div class="setting-row"><button class="btn-small" id="sd-check" type="button">Check connection</button><span id="sd-check-out"></span></div>
		<h3>Location</h3>
		<p id="sd-city-now"></p>
		${row('Search city', '<input id="sd-q" type="search" placeholder="e.g. Kyiv">')}
		${row('Results', '<select id="sd-results" disabled><option value="">Search for a city first</option></select>')}
		<div class="setting-row"><button class="btn-small" id="sd-search" type="button">Search</button></div>
		<h3>Format</h3>
		${row('Language', `<select id="sd-lang">${options(Object.entries(LANGS), cfg.lang)}</select>`)}
		${row('Temperature', `<select id="sd-unit">${options([['c', '°C'], ['f', '°F']], cfg.unit || 'c')}</select>`)}
		${row('Time', `<select id="sd-tf">${options([['auto', 'From language'], ['24', '24-hour'], ['12', '12-hour']], cfg.tf || 'auto')}</select>`)}
		${row('Week starts', `<select id="sd-ws">${options([['auto', 'From location'], ['mon', 'Monday'], ['sun', 'Sunday']], cfg.ws || 'auto')}</select>`)}
		<h3>Screen</h3>
		<p id="sd-device" style="color:var(--muted-color)"></p>
		${row('Orientation', `<select id="sd-orient">${options(ORIENTS, cfg.orient || 'auto')}</select>`)}
		<h3>Blocks</h3>
		${BLOCKS.map(([k, l]) => `<label style="display:block;margin:4px 0"><input type="checkbox" data-block="${k}"${blocksOn.has(k) ? ' checked' : ''}> ${esc(l)}</label>`).join('')}
		<div class="setting-row" style="margin-top:12px">
			<button class="btn-small btn-add" id="sd-save" type="button">Save</button>
			<button class="btn-small" id="sd-preview-btn" type="button">Preview</button>
		</div>
		<div id="sd-preview" style="margin-top:12px"></div>
		<h3>Book titles</h3>
		<p>The reader only tells the server the file name of the book. This reads the title and author from each EPUB once and stores them next to the book, so the sleep screen shows real titles.</p>
		<div class="setting-row"><button class="btn-small" id="sd-scan" type="button">Read titles from EPUB files</button><span id="sd-scan-out"></span></div>
		<p style="color:var(--muted-color)">Set Settings › Display › Sleep Screen to <b>Custom</b> on the reader. Weather data by <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo</a> (CC BY 4.0).</p>
	`;

	const status = (m) => { $('#sd-status').textContent = m; };
	$('#sd-server').value = cfg.server || '';
	$('#sd-key').value = cfg.key || '';
	const showCity = () => {
		$('#sd-city-now').textContent = cfg.lat ? 'Current: ' + decodeURIComponent(cfg.city || '') + ` (${cfg.lat}, ${cfg.lon})` : 'No location yet: weather is off until you pick a city.';
	};
	showCity();

	function buildQuery() {
		const q = new URLSearchParams();
		for (const k of ['lang', 'lat', 'lon', 'cc', 'unit', 'tf', 'ws', 'dev', 'orient', 'ro', 'blocks']) {
			if (cfg[k] !== undefined && cfg[k] !== '') q.set(k, cfg[k]);
		}
		if (cfg.city) q.set('city', decodeURIComponent(cfg.city));
		return q.toString();
	}

	async function save() {
		cfg.query = buildQuery();
		// config.json must stay flat and string-valued: the reader substitutes {cfg.*} as text.
		for (const k of Object.keys(cfg)) cfg[k] = String(cfg[k]);
		await api.writeFile(configPath, b64(JSON.stringify(cfg)));
	}

	function readForm() {
		cfg.server = $('#sd-server').value.trim().replace(/\/+$/, '');
		cfg.key = $('#sd-key').value.trim();
		cfg.lang = $('#sd-lang').value;
		cfg.unit = $('#sd-unit').value;
		cfg.tf = $('#sd-tf').value;
		cfg.ws = $('#sd-ws').value;
		cfg.orient = $('#sd-orient').value;
		cfg.blocks = [...container.querySelectorAll('[data-block]')].filter((c) => c.checked).map((c) => c.dataset.block).join(',');
	}

	// Detect the reader model, its reading orientation and a stable per-plugin device id.
	async function detect() {
		let changed = false;
		try {
			const st = await (await fetch('/api/status?plugin=' + encodeURIComponent(api.name))).json();
			const dev = st.device === 'X3' ? 'X3' : 'X4';
			if (cfg.dev !== dev) { cfg.dev = dev; changed = true; }
			if (st.deviceId && cfg.device_id !== st.deviceId.slice(0, 32)) { cfg.device_id = st.deviceId.slice(0, 32); changed = true; }
		} catch { /* older firmware: keep what we have */ }
		try {
			const items = await (await fetch('/api/settings?keys=orientation')).json();
			const o = Array.isArray(items) && items.find((i) => i.key === 'orientation');
			if (o && String(o.value) !== cfg.ro) { cfg.ro = String(o.value); changed = true; }
		} catch { /* not available */ }
		if (!cfg.device_id) { cfg.device_id = 'reader' + Math.random().toString(36).slice(2, 10); changed = true; }
		const ro = READER_ORIENT[Number(cfg.ro) || 0];
		$('#sd-device').textContent = `Detected: ${cfg.dev || 'X4'}, reading orientation ${ro.replace('_', ' ')}. Opening this page again picks up changes.`;
		return changed;
	}

	async function relayJson(method, url, headers = {}) {
		const r = await api.relay(method, url, { Accept: 'application/json', ...headers }, '');
		if (r.status < 200 || r.status >= 300) throw new Error('HTTP ' + r.status);
		return JSON.parse(r.body || '{}');
	}

	$('#sd-check').onclick = async () => {
		readForm();
		const out = $('#sd-check-out');
		out.textContent = ' Checking…';
		try {
			const j = await relayJson('GET', cfg.server + '/v1/ping', { 'X-Key': cfg.key });
			out.textContent = ' Connected, server ' + j.version;
		} catch (e) {
			out.textContent = ' Failed: ' + e.message + (String(e.message).includes('401') ? ' (wrong key)' : '');
		}
	};

	let places = [];
	$('#sd-search').onclick = async () => {
		const term = $('#sd-q').value.trim();
		if (term.length < 2) return status('Type at least two letters.');
		const sel = $('#sd-results');
		sel.disabled = true;
		sel.replaceChildren(new Option('Searching…', ''));
		try {
			const u = new URL('https://geocoding-api.open-meteo.com/v1/search');
			u.searchParams.set('name', term);
			u.searchParams.set('count', '10');
			u.searchParams.set('language', $('#sd-lang').value);
			u.searchParams.set('format', 'json');
			const j = await relayJson('GET', u.toString());
			places = (j.results || []).filter((p) => Number.isFinite(p.latitude) && Number.isFinite(p.longitude));
			sel.replaceChildren(new Option(places.length ? 'Select a city…' : 'No cities found', ''));
			places.forEach((p, i) => sel.add(new Option([p.name, p.admin1, p.country].filter(Boolean).join(', '), String(i))));
			sel.disabled = !places.length;
		} catch (e) {
			sel.replaceChildren(new Option('Search failed', ''));
			status('City search failed: ' + e.message);
		}
	};
	$('#sd-q').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('#sd-search').click(); });
	$('#sd-results').onchange = () => {
		const p = places[Number($('#sd-results').value)];
		if (!p || $('#sd-results').value === '') return;
		cfg.lat = String(Math.round(p.latitude * 1000) / 1000);
		cfg.lon = String(Math.round(p.longitude * 1000) / 1000);
		cfg.city = encodeURIComponent(p.name);
		cfg.cc = p.country_code || '';
		showCity();
		status('City selected. Press Save.');
	};

	$('#sd-save').onclick = async () => {
		readForm();
		if (!/^https?:\/\/[^\s/]+/.test(cfg.server)) return status('Enter the server address, like http://192.168.1.20:8787');
		try {
			await save();
			status('Saved. The next sleep screen uses these settings.');
		} catch (e) {
			status('Could not save: ' + e.message);
		}
	};

	$('#sd-preview-btn').onclick = () => {
		readForm();
		if (!cfg.server) return status('Enter the server address first.');
		const u = cfg.server + '/v1/preview.png?' + buildQuery() + '&sample=1&device=' + encodeURIComponent(cfg.device_id || '') + '&key=' + encodeURIComponent(cfg.key) + '&t=' + Date.now();
		$('#sd-preview').innerHTML = `<img alt="Sleep screen preview" style="max-width:100%;border:1px solid var(--border-color)" src="${esc(u)}"><p style="color:var(--muted-color)">Your browser loads the preview straight from the server, so it must be on the same network. Without reading data yet, a sample book is shown.</p>`;
	};

	// ---------------------------------------------------------------- EPUB titles

	async function inflateRaw(bytes) {
		const ds = new DecompressionStream('deflate-raw');
		const stream = new Blob([bytes]).stream().pipeThrough(ds);
		return new Uint8Array(await new Response(stream).arrayBuffer());
	}

	async function zipEntries(buf) {
		const v = new DataView(buf);
		let eocd = -1;
		for (let i = buf.byteLength - 22; i >= Math.max(0, buf.byteLength - 65557); i--) {
			if (v.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
		}
		if (eocd < 0) throw new Error('not a zip');
		const count = v.getUint16(eocd + 10, true);
		let p = v.getUint32(eocd + 16, true);
		const dec = new TextDecoder();
		const entries = {};
		for (let n = 0; n < count && v.getUint32(p, true) === 0x02014b50; n++) {
			const method = v.getUint16(p + 10, true);
			const size = v.getUint32(p + 20, true);
			const nameLen = v.getUint16(p + 28, true);
			const extraLen = v.getUint16(p + 30, true);
			const commentLen = v.getUint16(p + 32, true);
			const local = v.getUint32(p + 42, true);
			const name = dec.decode(new Uint8Array(buf, p + 46, nameLen));
			entries[name] = { method, size, local };
			p += 46 + nameLen + extraLen + commentLen;
		}
		return async (name) => {
			const e = entries[name];
			if (!e) return null;
			const start = e.local + 30 + v.getUint16(e.local + 26, true) + v.getUint16(e.local + 28, true);
			const raw = new Uint8Array(buf, start, e.size);
			const data = e.method === 8 ? await inflateRaw(raw) : raw;
			return new TextDecoder().decode(data);
		};
	}

	async function epubMeta(path) {
		const r = await fetch('/download?path=' + encodeURIComponent(path));
		if (!r.ok) throw new Error('HTTP ' + r.status);
		const read = await zipEntries(await r.arrayBuffer());
		const containerXml = await read('META-INF/container.xml');
		if (!containerXml) throw new Error('no container.xml');
		const rootfile = new DOMParser().parseFromString(containerXml, 'application/xml').getElementsByTagName('rootfile')[0];
		const opfPath = rootfile && rootfile.getAttribute('full-path');
		const opf = opfPath && await read(opfPath);
		if (!opf) throw new Error('no OPF');
		const doc = new DOMParser().parseFromString(opf, 'application/xml');
		const first = (tag) => {
			const el = doc.getElementsByTagNameNS('http://purl.org/dc/elements/1.1/', tag)[0];
			return el ? el.textContent.replace(/\s+/g, ' ').trim() : '';
		};
		return { title: first('title'), author: first('creator') };
	}

	async function listEpubs(dir, depth, out) {
		let items = [];
		try {
			items = await (await fetch('/api/files?path=' + encodeURIComponent(dir))).json();
		} catch {
			return out;
		}
		for (const it of items) {
			if (it.name.startsWith('.') || ['plugins', 'sleep', 'XTCache', 'System Volume Information'].includes(it.name)) continue;
			const path = (dir === '/' ? '' : dir) + '/' + it.name;
			if (it.isDirectory && depth < 4) await listEpubs(path, depth + 1, out);
			else if (it.isEpub && it.size <= 40 * 1024 * 1024) out.push(path);
		}
		return out;
	}

	$('#sd-scan').onclick = async () => {
		const out = $('#sd-scan-out');
		const btn = $('#sd-scan');
		btn.disabled = true;
		try {
			out.textContent = ' Looking for books…';
			const books = await listEpubs('/', 0, []);
			let done = 0, added = 0, failed = 0;
			for (const book of books) {
				done++;
				out.textContent = ` ${done} / ${books.length}…`;
				const metaPath = book + '.meta.json';
				const meta = (await readJson(metaPath)) || {};
				if (meta.sdash_title) continue;
				try {
					const m = await epubMeta(book);
					if (!m.title) continue;
					meta.sdash_title = m.title.slice(0, 120);
					if (m.author) meta.sdash_author = m.author.slice(0, 80);
					await api.writeFile(metaPath, b64(JSON.stringify(meta)));
					added++;
				} catch {
					failed++;
				}
			}
			out.textContent = ` Done: ${added} new titles from ${books.length} books${failed ? `, ${failed} could not be read` : ''}.`;
		} catch (e) {
			out.textContent = ' Failed: ' + e.message;
		} finally {
			btn.disabled = false;
		}
	};

	// ---------------------------------------------------------------- start

	const changed = await detect();
	if (changed && cfg.server) {
		try {
			await save();
			status('Reader model or orientation changed: settings updated.');
		} catch (e) {
			status('Could not update config.json: ' + e.message);
		}
	} else {
		status(cfg.server ? 'Settings loaded.' : 'Enter your server address and key, pick a city, then Save.');
	}
});
