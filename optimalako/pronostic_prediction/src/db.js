import pg from 'pg';
import { config } from './config.js';

// Base Postgres (Neon en prod, Docker local en dev). L'ancienne version SQLite
// a été migrée le 08/07 : un Space Hugging Face a un disque éphémère, la base
// doit vivre à l'extérieur.

let pool;

export function getPool() {
  if (pool) return pool;
  if (!config.databaseUrl) {
    console.error(
      [
        'DATABASE_URL manquant dans .env.',
        'Base gratuite : https://neon.tech → New Project → copier la connection string.',
        'Exemple : postgresql://user:pass@ep-xxxx.eu-central-1.aws.neon.tech/neondb?sslmode=require',
      ].join('\n')
    );
    process.exit(1);
  }
  const isLocal = /localhost|127\.0\.0\.1/.test(config.databaseUrl);
  pool = new pg.Pool({
    connectionString: config.databaseUrl,
    ssl: isLocal ? false : { rejectUnauthorized: false },
    max: 5,
  });
  return pool;
}

let migrated = false;

export async function getDb() {
  const p = getPool();
  if (!migrated) {
    await migrate(p);
    migrated = true;
  }
  return p;
}

async function migrate(p) {
  await p.query(`
    CREATE TABLE IF NOT EXISTS teams (
      id INTEGER PRIMARY KEY,
      name TEXT NOT NULL,
      short_name TEXT,
      tla TEXT,
      crest TEXT
    );

    CREATE TABLE IF NOT EXISTS matches (
      id INTEGER PRIMARY KEY,
      utc_date TIMESTAMPTZ NOT NULL,
      status TEXT NOT NULL,
      stage TEXT,
      "group" TEXT,
      home_team_id INTEGER REFERENCES teams(id),
      away_team_id INTEGER REFERENCES teams(id),
      home_score INTEGER,
      away_score INTEGER,
      duration TEXT,
      home_penalties INTEGER,
      away_penalties INTEGER,
      winner TEXT,
      last_synced_at TIMESTAMPTZ NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_matches_date ON matches(utc_date);
    CREATE INDEX IF NOT EXISTS idx_matches_status ON matches(status);

    CREATE TABLE IF NOT EXISTS scorers (
      team_id INTEGER REFERENCES teams(id),
      player_id INTEGER PRIMARY KEY,
      player_name TEXT NOT NULL,
      position TEXT,
      goals INTEGER NOT NULL DEFAULT 0,
      assists INTEGER,
      penalties INTEGER,
      last_synced_at TIMESTAMPTZ NOT NULL
    );

    CREATE TABLE IF NOT EXISTS predictions (
      id SERIAL PRIMARY KEY,
      match_id INTEGER NOT NULL REFERENCES matches(id),
      type TEXT NOT NULL,
      value TEXT NOT NULL,
      confidence TEXT NOT NULL,
      tier TEXT NOT NULL DEFAULT 'free',
      created_at TIMESTAMPTZ NOT NULL,
      locked_at TIMESTAMPTZ,
      outcome TEXT,
      verified_at TIMESTAMPTZ
    );
    CREATE INDEX IF NOT EXISTS idx_predictions_match ON predictions(match_id);
  `);
}

export async function upsertTeam(db, t) {
  await db.query(
    `INSERT INTO teams (id, name, short_name, tla, crest) VALUES ($1, $2, $3, $4, $5)
     ON CONFLICT(id) DO UPDATE SET name=EXCLUDED.name, short_name=EXCLUDED.short_name,
       tla=EXCLUDED.tla, crest=EXCLUDED.crest`,
    [t.id, t.name, t.shortName ?? null, t.tla ?? null, t.crest ?? null]
  );
}

export async function upsertMatch(db, m) {
  // Après une séance de tirs au but, fullTime peut contenir les tirs (quirk API
  // constaté le 07/07) : on stocke le score effectif 120 min reconstruit.
  let ft = { home: m.score?.fullTime?.home ?? null, away: m.score?.fullTime?.away ?? null };
  if (m.score?.duration === 'PENALTY_SHOOTOUT' && m.score.regularTime?.home != null) {
    ft = {
      home: m.score.regularTime.home + (m.score.extraTime?.home ?? 0),
      away: m.score.regularTime.away + (m.score.extraTime?.away ?? 0),
    };
  }
  await db.query(
    `INSERT INTO matches (id, utc_date, status, stage, "group", home_team_id, away_team_id,
       home_score, away_score, duration, home_penalties, away_penalties, winner, last_synced_at)
     VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, now())
     ON CONFLICT(id) DO UPDATE SET utc_date=EXCLUDED.utc_date, status=EXCLUDED.status,
       stage=EXCLUDED.stage, "group"=EXCLUDED."group",
       home_score=EXCLUDED.home_score, away_score=EXCLUDED.away_score,
       duration=EXCLUDED.duration, home_penalties=EXCLUDED.home_penalties,
       away_penalties=EXCLUDED.away_penalties, winner=EXCLUDED.winner,
       last_synced_at=EXCLUDED.last_synced_at`,
    [
      m.id, m.utcDate, m.status, m.stage ?? null, m.group ?? null,
      m.homeTeam?.id ?? null, m.awayTeam?.id ?? null,
      ft.home, ft.away,
      m.score?.duration ?? null,
      m.score?.penalties?.home ?? null, m.score?.penalties?.away ?? null,
      m.score?.winner ?? null,
    ]
  );
}

export async function upsertScorer(db, s) {
  await db.query(
    `INSERT INTO scorers (team_id, player_id, player_name, position, goals, assists, penalties, last_synced_at)
     VALUES ($1, $2, $3, $4, $5, $6, $7, now())
     ON CONFLICT(player_id) DO UPDATE SET team_id=EXCLUDED.team_id, goals=EXCLUDED.goals,
       assists=EXCLUDED.assists, penalties=EXCLUDED.penalties, last_synced_at=EXCLUDED.last_synced_at`,
    [s.team?.id ?? null, s.player?.id, s.player?.name, s.player?.position ?? null,
     s.goals ?? 0, s.assists ?? null, s.penalties ?? null]
  );
}
