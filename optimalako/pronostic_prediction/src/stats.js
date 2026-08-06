import { getDb } from './db.js';

async function findTeam(db, query) {
  const q = `%${query}%`;
  const { rows } = await db.query(
    `SELECT * FROM teams
     WHERE name ILIKE $1 OR short_name ILIKE $1 OR tla = UPPER($2)
     ORDER BY LENGTH(name) LIMIT 1`,
    [q, query]
  );
  if (!rows[0]) throw new Error(`Équipe introuvable : "${query}". Lance d'abord un sync.`);
  return rows[0];
}

// Parcours d'une équipe : tous ses matchs TERMINÉS avant une date limite (optionnelle).
// beforeDate sert à figer l'analyse "jusqu'à l'affrontement" — clé pour la calibration.
export async function teamJourney(query, beforeDate = null) {
  const db = await getDb();
  const team = await findTeam(db, query);

  const { rows } = await db.query(
    `SELECT m.*, th.name AS home_name, ta.name AS away_name
     FROM matches m
     JOIN teams th ON th.id = m.home_team_id
     JOIN teams ta ON ta.id = m.away_team_id
     WHERE (m.home_team_id = $1 OR m.away_team_id = $1)
       AND m.status = 'FINISHED'
       AND ($2::timestamptz IS NULL OR m.utc_date < $2::timestamptz)
     ORDER BY m.utc_date`,
    [team.id, beforeDate]
  );

  const journey = rows.map((m) => {
    const home = m.home_team_id === team.id;
    const gf = home ? m.home_score : m.away_score;
    const ga = home ? m.away_score : m.home_score;
    const isDraw = m.winner === 'DRAW' || (m.winner == null && m.home_score === m.away_score);
    const result = isDraw ? 'N' : (m.winner === 'HOME_TEAM') === home ? 'V' : 'D';
    const suffix =
      m.duration === 'PENALTY_SHOOTOUT' ? ` (tab ${m.home_penalties}-${m.away_penalties})`
      : m.duration === 'EXTRA_TIME' ? ' (ap)' : '';
    return {
      date: m.utc_date.toISOString(), stage: m.stage,
      opponent: home ? m.away_name : m.home_name,
      score: `${m.home_score}-${m.away_score}${suffix}`,
      gf, ga, result,
    };
  });

  const agg = {
    played: journey.length,
    wins: journey.filter((j) => j.result === 'V').length,
    draws: journey.filter((j) => j.result === 'N').length,
    losses: journey.filter((j) => j.result === 'D').length,
    goalsFor: journey.reduce((s, j) => s + (j.gf ?? 0), 0),
    goalsAgainst: journey.reduce((s, j) => s + (j.ga ?? 0), 0),
    cleanSheets: journey.filter((j) => j.ga === 0).length,
    scoredEveryMatch: journey.length > 0 && journey.every((j) => (j.gf ?? 0) > 0),
    form: journey.map((j) => j.result).join(''),
  };

  const scorers = (await db.query(
    `SELECT player_name, position, goals, assists, penalties
     FROM scorers WHERE team_id = $1 ORDER BY goals DESC`,
    [team.id]
  )).rows;

  return { team: { id: team.id, name: team.name, tla: team.tla }, journey, agg, scorers };
}

// Dossier d'affrontement : les deux parcours figés à la date du match.
// C'est l'input structuré des agents de prédiction.
export async function matchup(queryA, queryB) {
  const db = await getDb();
  const a = await findTeam(db, queryA);
  const b = await findTeam(db, queryB);

  const { rows } = await db.query(
    `SELECT * FROM matches
     WHERE (home_team_id = $1 AND away_team_id = $2) OR (home_team_id = $2 AND away_team_id = $1)
     ORDER BY utc_date DESC LIMIT 1`,
    [a.id, b.id]
  );
  const match = rows[0];
  const cutoff = match?.utc_date?.toISOString() ?? null;
  return {
    match: match
      ? { id: match.id, date: cutoff, stage: match.stage, status: match.status }
      : null,
    teamA: await teamJourney(queryA, cutoff),
    teamB: await teamJourney(queryB, cutoff),
  };
}

export async function upcomingMatches(limit = 10) {
  const db = await getDb();
  return (await db.query(
    `SELECT m.id, m.utc_date, m.stage, th.name AS home, ta.name AS away, m.status
     FROM matches m
     JOIN teams th ON th.id = m.home_team_id
     JOIN teams ta ON ta.id = m.away_team_id
     WHERE m.status IN ('SCHEDULED', 'TIMED')
     ORDER BY m.utc_date LIMIT $1`,
    [limit]
  )).rows;
}
