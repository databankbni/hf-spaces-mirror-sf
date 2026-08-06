import { getDb, upsertTeam, upsertMatch, upsertScorer } from './db.js';
import { fetchMatches, fetchScorers } from './api.js';

// Synchronise équipes + matchs + buteurs de la compétition (2 appels API)
export async function sync() {
  const db = await getDb();

  const { matches } = await fetchMatches();
  const teams = new Map();
  for (const m of matches) {
    if (m.homeTeam?.id) teams.set(m.homeTeam.id, m.homeTeam);
    if (m.awayTeam?.id) teams.set(m.awayTeam.id, m.awayTeam);
  }

  for (const t of teams.values()) await upsertTeam(db, t);
  for (const m of matches) await upsertMatch(db, m);
  console.log(`${teams.size} équipes, ${matches.length} matchs synchronisés.`);

  try {
    const { scorers } = await fetchScorers(50);
    for (const s of scorers) await upsertScorer(db, s);
    console.log(`${scorers.length} buteurs synchronisés.`);
  } catch (e) {
    // Le classement des buteurs peut être indisponible selon la compétition/le tier
    console.warn(`Buteurs non synchronisés : ${e.message}`);
  }
}
