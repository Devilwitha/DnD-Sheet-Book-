// Relay für Fehlerberichte der App „DnD Lokal“: nimmt Berichte an und legt GitHub-Issues an.
//
// Einrichtung: siehe README.md in diesem Ordner. Benötigt in Cloudflare:
//   GITHUB_TOKEN  (Secret)   fein granulierter Token, nur dieses Repo, „Issues: Read and write“
//   GITHUB_REPO   (Variable) z. B. Devilwitha/DnD-Sheet-Book-
//
// Sicherheit: Der Endpunkt ist öffentlich. Angenommen werden deshalb nur strukturierte
// Logzeilen ohne freien Text (dieselben Regeln wie utils/crash_report.py; ein Test prüft,
// dass LINE_PATTERN und FIELDS in beiden Dateien gleich sind). Die Issues liest eine
// automatische Claude-Aufgabe, die daraus Fehlerbehebungen baut.

const LINE_PATTERN = '^\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2},\\d{3} (INFO|WARNING|ERROR) [a-z][a-z_]{0,39}( [a-z][a-z_]{0,29}=[A-Za-z0-9_.:,<>+\\-]{0,500})*$';
const FIELDS = {
  kind: '^(crash|export)$',
  version: '^[0-9A-Za-z.+\\-]{1,40}$',
  build: '^[0-9a-f]{0,40}$',
  platform: '^[a-z0-9]{1,16}$',
  system: '^[A-Za-z0-9 .()\\-]{0,40}$',
  device: '^[A-Za-z0-9 .()+\\-]{0,48}$',
  install: '^[0-9a-f]{16}$',
};
const LINE = new RegExp(LINE_PATTERN);
const MAX_LINES = 60;
const MAX_BODY = 48 * 1024;
const MAX_ERRORS = 3;        // höchstens so viele verschiedene Fehler pro Bericht
const PER_HOUR = 6;          // Berichte pro Absender und Stunde
const LABEL = 'crash-report';

export default {
  async fetch(request, env) {
    if (request.method !== 'POST') {
      return reply({ ok: false, error: 'Nur POST' }, 405);
    }
    if (Number(request.headers.get('content-length') || 0) > MAX_BODY) {
      return reply({ ok: false, error: 'Bericht zu groß' }, 413);
    }
    const text = await request.text();
    if (text.length > MAX_BODY) {
      return reply({ ok: false, error: 'Bericht zu groß' }, 413);
    }
    let payload;
    try {
      payload = JSON.parse(text);
    } catch (e) {
      return reply({ ok: false, error: 'Kein JSON' }, 400);
    }
    const problem = validate(payload);
    if (problem) {
      return reply({ ok: false, error: problem }, 400);
    }
    if (await limited(request)) {
      return reply({ ok: false, error: 'Zu viele Berichte, bitte später erneut versuchen.' }, 429);
    }
    try {
      return reply({ ok: true, ...(await file(payload, env)) });
    } catch (e) {
      return reply({ ok: false, error: 'GitHub nicht erreichbar' }, 502);
    }
  },
};

export function validate(payload) {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    return 'Ungültiger Bericht';
  }
  const expected = [...Object.keys(FIELDS), 'lines'].sort().join(',');
  if (Object.keys(payload).sort().join(',') !== expected) {
    return 'Unbekannte oder fehlende Felder';
  }
  for (const [key, rule] of Object.entries(FIELDS)) {
    if (typeof payload[key] !== 'string' || !new RegExp(rule).test(payload[key])) {
      return 'Ungültiges Feld: ' + key;
    }
  }
  const lines = payload.lines;
  if (!Array.isArray(lines) || lines.length === 0 || lines.length > MAX_LINES) {
    return 'Ungültige Zeilenzahl';
  }
  for (const line of lines) {
    if (typeof line !== 'string' || line.length > 600 || !LINE.test(line)) {
      return 'Ungültige Logzeile';
    }
  }
  return null;
}

// Fehlerzeilen "… ERROR ereignis class=X frames=a.py:1:f,…" → je Fehlerart eine Signatur
export async function errors(lines) {
  const found = new Map();
  for (const line of lines) {
    const parts = line.split(' ');
    if (parts[2] !== 'ERROR') {
      continue;
    }
    const event = parts[3];
    const fields = Object.fromEntries(parts.slice(4).map((part) => {
      const at = part.indexOf('=');
      return [part.slice(0, at), part.slice(at + 1)];
    }));
    const key = `${event}|${fields.class || ''}|${fields.frames || ''}`;
    if (!found.has(key)) {
      found.set(key, { event, cls: fields.class || 'Fehler', frames: fields.frames || '', line,
                       sig: await digest(key) });
    }
  }
  return [...found.values()].slice(0, MAX_ERRORS);
}

async function digest(text) {
  const data = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return [...new Uint8Array(data)].slice(0, 5).map((b) => b.toString(16).padStart(2, '0')).join('');
}

async function file(payload, env) {
  const found = await errors(payload.lines);
  if (found.length === 0) {
    return { issue: null, duplicate: false, note: 'Keine Fehler in den Logs' };
  }
  await ensureLabel(env);
  let first = null;
  let duplicate = true;
  for (const error of found) {
    const existing = await search(env, error.sig);
    let url;
    if (existing) {
      await github(env, `/repos/${env.GITHUB_REPO}/issues/${existing.number}/comments`, 'POST',
                   { body: 'Erneut aufgetreten.\n\n' + facts(payload) });
      url = existing.html_url;
    } else {
      duplicate = false;
      const last = error.frames.split(',').pop() || '?';
      const issue = await github(env, `/repos/${env.GITHUB_REPO}/issues`, 'POST', {
        title: `Fehler: ${error.cls} bei ${error.event} (${last}) [sig:${error.sig}]`,
        body: body(payload, error),
        labels: [LABEL],
      });
      url = issue.html_url;
    }
    first = first || url;
  }
  return { issue: first, duplicate };
}

function facts(payload) {
  const rows = [['Version', payload.version], ['Build', payload.build || '–'], ['Plattform', payload.platform],
                ['System', payload.system || '–'], ['Gerät', payload.device || '–'], ['Art', payload.kind]];
  return '| Feld | Wert |\n|---|---|\n' + rows.map(([k, v]) => `| ${k} | ${v} |`).join('\n');
}

function body(payload, error) {
  return [
    'Automatischer Fehlerbericht der App (nur strukturierte Logzeilen, vom Relay geprüft).',
    '',
    facts(payload),
    '',
    '**Fehler**',
    '```',
    error.line.slice(24),
    '```',
    '',
    '<details><summary>Logzeilen</summary>',
    '',
    '```',
    ...payload.lines,
    '```',
    '</details>',
  ].join('\n');
}

async function search(env, sig) {
  const query = `repo:${env.GITHUB_REPO} is:issue is:open label:${LABEL} in:title "sig:${sig}"`;
  const result = await github(env, '/search/issues?per_page=1&q=' + encodeURIComponent(query), 'GET');
  return result.items && result.items.length ? result.items[0] : null;
}

async function ensureLabel(env) {
  const response = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/labels`, {
    method: 'POST', headers: headers(env),
    body: JSON.stringify({ name: LABEL, color: 'd73a4a', description: 'Automatischer Fehlerbericht aus der App' }),
  });
  if (!response.ok && response.status !== 422) {   // 422: gibt es schon
    throw new Error('label ' + response.status);
  }
}

async function github(env, path, method, data) {
  const response = await fetch('https://api.github.com' + path, {
    method, headers: headers(env), body: data === undefined ? undefined : JSON.stringify(data),
  });
  if (!response.ok) {
    throw new Error(`${method} ${path.split('?')[0]} ${response.status}`);
  }
  return response.json();
}

function headers(env) {
  return {
    Authorization: 'Bearer ' + env.GITHUB_TOKEN,
    Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
    'User-Agent': 'dnd-crash-relay',
    'Content-Type': 'application/json',
  };
}

// Einfache Bremse je Absender (IP nur als Hash im Cache, nichts wird gespeichert).
async function limited(request) {
  if (typeof caches === 'undefined') {
    return false;
  }
  const ip = request.headers.get('cf-connecting-ip') || 'unbekannt';
  const hour = Math.floor(Date.now() / 3600000);
  const key = new Request(`https://rate.limit/${await digest(ip + '|' + hour)}`);
  const cache = caches.default;
  const hit = await cache.match(key);
  const count = hit ? Number(await hit.text()) : 0;
  if (count >= PER_HOUR) {
    return true;
  }
  await cache.put(key, new Response(String(count + 1), { headers: { 'Cache-Control': 'max-age=3600' } }));
  return false;
}

function reply(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status, headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
}
