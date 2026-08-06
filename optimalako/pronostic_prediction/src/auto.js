import { getDb } from './db.js';
import { sync } from './sync.js';
import { predictMatch, lockMatch } from './predict.js';
import { verifyPending } from './verify.js';

// Chef d'orchestre idempotent, pensé pour un cron toutes les 15 minutes :
//   1. synchronise les données officielles
//   2. prédit les matchs à venir (< 48 h) qui n'ont encore aucune prédiction
//   3. verrouille les prédictions des matchs dont le coup d'envoi est passé
//   4. vérifie les prédictions verrouillées des matchs terminés (H+110 min)
// Chaque étape ne fait que ce qui est dû : le relancer ne crée jamais de doublon.
export async function auto() {
  const db = await getDb();

  console.log('[1/4] Synchronisation…');
  await sync();

  console.log('[2/4] Prédictions manquantes…');
  const toPredict = (await db.query(`
    SELECT m.id, th.name AS home, ta.name AS away, m.utc_date
    FROM matches m
    JOIN teams th ON th.id = m.home_team_id
    JOIN teams ta ON ta.id = m.away_team_id
    WHERE m.status IN ('SCHEDULED', 'TIMED')
      AND m.utc_date BETWEEN now() AND now() + interval '48 hours'
      AND NOT EXISTS (SELECT 1 FROM predictions p WHERE p.match_id = m.id)
    ORDER BY m.utc_date
  `)).rows;
  if (toPredict.length === 0) console.log('  Rien à prédire.');
  for (const m of toPredict) {
    console.log(`  Prédiction ${m.home} - ${m.away} (${m.utc_date})…`);
    try {
      const out = await predictMatch(m.home, m.away);
      console.log(`  → ${out.predictions.map((p) => `${p.type}=${p.value}`).join(', ')}`);
    } catch (e) {
      console.error(`  Échec (on retentera au prochain passage) : ${e.message}`);
    }
  }

  console.log('[3/4] Verrouillage des coups d\'envoi passés…');
  const toLock = (await db.query(`
    SELECT DISTINCT p.match_id FROM predictions p
    JOIN matches m ON m.id = p.match_id
    WHERE p.locked_at IS NULL AND m.utc_date <= now()
  `)).rows;
  if (toLock.length === 0) console.log('  Rien à verrouiller.');
  for (const { match_id } of toLock) {
    console.log(`  Match #${match_id} : ${await lockMatch(match_id)} prédiction(s) verrouillée(s).`);
  }

  console.log('[4/4] Vérification post-match…');
  await verifyPending();

  console.log('Passage terminé.');
}
