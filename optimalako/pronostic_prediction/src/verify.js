import { getDb, upsertMatch } from './db.js';
import { fetchMatch } from './api.js';

// Vérifie les prédictions verrouillées dont le match devrait être terminé (H+110min et plus).
// Boucle de calibration : prédiction figée → résultat réel → outcome.
export async function verifyPending() {
  const db = await getDb();

  const pending = (await db.query(
    `SELECT DISTINCT p.match_id
     FROM predictions p
     JOIN matches m ON m.id = p.match_id
     WHERE p.outcome IS NULL AND p.locked_at IS NOT NULL
       AND m.utc_date + interval '110 minutes' < now()`
  )).rows;

  if (pending.length === 0) {
    console.log('Aucune prédiction en attente de vérification.');
    return;
  }

  for (const { match_id } of pending) {
    const fresh = await fetchMatch(match_id);
    await upsertMatch(db, fresh);
    if (fresh.status !== 'FINISHED') {
      console.log(`Match ${match_id} pas encore terminé (${fresh.status}), on repassera.`);
      continue;
    }
    const preds = (await db.query(
      `SELECT * FROM predictions WHERE match_id = $1 AND outcome IS NULL`, [match_id]
    )).rows;
    for (const p of preds) {
      const outcome = judge(p, fresh);
      await db.query(
        `UPDATE predictions SET outcome = $1, verified_at = now() WHERE id = $2`,
        [outcome, p.id]
      );
      console.log(`Prédiction #${p.id} (${p.type}=${p.value}) → ${outcome}`);
    }
  }
}

// Score effectif du match (90 ou 120 min). Piège vérifié en réel le 07/07 :
// pendant une séance de tirs au but, l'API écrit les tirs dans fullTime —
// on reconstruit donc depuis regularTime + extraTime quand il y a eu une séance.
function effectiveScore(score) {
  if (score?.duration === 'PENALTY_SHOOTOUT' && score.regularTime?.home != null) {
    return {
      home: score.regularTime.home + (score.extraTime?.home ?? 0),
      away: score.regularTime.away + (score.extraTime?.away ?? 0),
    };
  }
  return { home: score?.fullTime?.home, away: score?.fullTime?.away };
}

// Compare une prédiction au résultat officiel. `void` = invérifiable automatiquement
// (ex: buteur, en attendant une source de buteurs par match).
function judge(p, match) {
  const { home, away } = effectiveScore(match.score);
  if (home == null || away == null) return 'void';
  const total = home + away;

  switch (p.type) {
    case 'over_1_5':
      return (total > 1.5) === (p.value === 'oui') ? 'correct' : 'incorrect';
    case 'over_2_5':
      return (total > 2.5) === (p.value === 'oui') ? 'correct' : 'incorrect';
    case 'exact_score':
      return p.value === `${home}-${away}` ? 'correct' : 'incorrect';
    case 'winner': {
      // Pari "vainqueur" = résultat sur 90 minutes. S'il y a eu prolongation,
      // c'est par définition un nul à la 90e, quel que soit le qualifié.
      const d = match.score?.duration;
      const label =
        d === 'EXTRA_TIME' || d === 'PENALTY_SHOOTOUT' ? 'nul'
        : match.score?.winner === 'DRAW' ? 'nul'
        : match.score?.winner === 'HOME_TEAM' ? 'domicile'
        : match.score?.winner === 'AWAY_TEAM' ? 'exterieur'
        : null;
      if (label === null) return 'void';
      return p.value === label ? 'correct' : 'incorrect';
    }
    default:
      return 'void';
  }
}

// Taux de réussite par type et par pastille — la matière première de la calibration
export async function calibrationReport() {
  const db = await getDb();
  return (await db.query(
    `SELECT type, confidence,
       COUNT(*) AS total,
       COUNT(*) FILTER (WHERE outcome = 'correct') AS correct,
       ROUND(100.0 * COUNT(*) FILTER (WHERE outcome = 'correct') / COUNT(*), 1) AS pct
     FROM predictions
     WHERE outcome IN ('correct', 'incorrect')
     GROUP BY type, confidence
     ORDER BY type, confidence`
  )).rows;
}
