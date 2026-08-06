import { config } from './config.js';

let lastCallAt = 0;
let availableThisMinute = Infinity;

// Client football-data.org — respecte le free tier (10 appels/min).
// Le débit s'adapte via l'en-tête X-Requests-Available-Minute (recommandation
// de l'auteur de l'API), le 429 ne sert que de filet de sécurité.
async function apiGet(pathname) {
  const interval = availableThisMinute <= 1 ? 61000 : config.apiMinIntervalMs;
  const wait = lastCallAt + interval - Date.now();
  if (wait > 0) await new Promise((r) => setTimeout(r, wait));
  lastCallAt = Date.now();

  const res = await fetch(`${config.apiBase}${pathname}`, {
    headers: { 'X-Auth-Token': config.apiToken },
  });

  const avail = res.headers.get('X-Requests-Available-Minute');
  if (avail != null) availableThisMinute = Number(avail);

  if (res.status === 429) {
    // Rate limit atteint malgré la temporisation : on attend le reset annoncé
    const retry = Number(res.headers.get('X-RequestCounter-Reset') || 60);
    console.warn(`Rate limit atteint, pause ${retry}s…`);
    await new Promise((r) => setTimeout(r, retry * 1000));
    return apiGet(pathname);
  }
  if (!res.ok) {
    throw new Error(`API ${res.status} sur ${pathname} : ${await res.text()}`);
  }
  return res.json();
}

export function fetchMatches() {
  return apiGet(`/competitions/${config.competition}/matches`);
}

export function fetchScorers(limit = 50) {
  return apiGet(`/competitions/${config.competition}/scorers?limit=${limit}`);
}

export function fetchMatch(matchId) {
  return apiGet(`/matches/${matchId}`);
}
