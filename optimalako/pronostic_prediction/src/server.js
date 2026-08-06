import express from 'express';
import cron from 'node-cron';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { getDb } from './db.js';
import { auto } from './auto.js';
import { calibrationReport } from './verify.js';

// Serveur unique (modèle SAE) : API + front statique + cron interne.
// Pensé pour un Space Hugging Face Docker (port 7860), gratuit.

const app = express();
const PORT = process.env.PORT || 7860;
const PUBLIC_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'public');

app.get('/api/health', (_req, res) => res.json({ ok: true }));

// Tout ce que le front affiche, en un seul appel
app.get('/api/board', async (_req, res) => {
  try {
    const db = await getDb();

    const upcoming = (await db.query(`
      SELECT m.id, m.utc_date, m.stage, m.status,
             th.name AS home, ta.name AS away,
             COALESCE(json_agg(json_build_object(
               'type', p.type, 'value', p.value, 'confidence', p.confidence,
               'tier', p.tier, 'locked', p.locked_at IS NOT NULL, 'outcome', p.outcome
             ) ORDER BY p.id) FILTER (WHERE p.id IS NOT NULL), '[]') AS predictions
      FROM matches m
      JOIN teams th ON th.id = m.home_team_id
      JOIN teams ta ON ta.id = m.away_team_id
      LEFT JOIN predictions p ON p.match_id = m.id
      WHERE m.status IN ('SCHEDULED', 'TIMED', 'IN_PLAY', 'PAUSED')
      GROUP BY m.id, th.name, ta.name
      ORDER BY m.utc_date LIMIT 12
    `)).rows;

    const verified = (await db.query(`
      SELECT m.id, m.utc_date, m.stage, m.home_score, m.away_score, m.duration,
             m.home_penalties, m.away_penalties,
             th.name AS home, ta.name AS away,
             COALESCE(json_agg(json_build_object(
               'type', p.type, 'value', p.value, 'confidence', p.confidence,
               'tier', p.tier, 'outcome', p.outcome
             ) ORDER BY p.id) FILTER (WHERE p.id IS NOT NULL), '[]') AS predictions
      FROM matches m
      JOIN teams th ON th.id = m.home_team_id
      JOIN teams ta ON ta.id = m.away_team_id
      JOIN predictions p ON p.match_id = m.id
      WHERE m.status = 'FINISHED'
      GROUP BY m.id, th.name, ta.name
      ORDER BY m.utc_date DESC LIMIT 6
    `)).rows;

    const results = (await db.query(`
      SELECT m.utc_date, m.stage, m.home_score, m.away_score, m.duration,
             m.home_penalties, m.away_penalties, th.name AS home, ta.name AS away
      FROM matches m
      JOIN teams th ON th.id = m.home_team_id
      JOIN teams ta ON ta.id = m.away_team_id
      WHERE m.status = 'FINISHED'
      ORDER BY m.utc_date DESC LIMIT 10
    `)).rows;

    const counts = (await db.query(
      `SELECT COUNT(*)::int AS teams FROM teams`
    )).rows[0];
    const matchCount = (await db.query(
      `SELECT COUNT(*)::int AS n, COUNT(*) FILTER (WHERE status IN ('SCHEDULED','TIMED'))::int AS coming FROM matches`
    )).rows[0];

    res.json({
      generatedAt: new Date().toISOString(),
      stats: { teams: counts.teams, matches: matchCount.n, upcoming: matchCount.coming },
      upcoming, verified, results,
      calibration: await calibrationReport(),
    });
  } catch (e) {
    console.error(e);
    res.status(500).json({ error: 'Erreur interne, réessayez dans un instant.' });
  }
});

app.use(express.static(PUBLIC_DIR));

app.listen(PORT, () => {
  console.log(`Pronostics en écoute sur :${PORT}`);
  // Cron interne : le passage auto toutes les 15 min (désactivable pour le dev)
  if (process.env.DISABLE_CRON !== '1') {
    cron.schedule('*/15 * * * *', async () => {
      console.log(`[cron ${new Date().toISOString()}] passage auto…`);
      try { await auto(); } catch (e) { console.error('[cron] échec :', e.message); }
    });
    // Un passage au démarrage pour rattraper ce qui est dû
    auto().catch((e) => console.error('[boot] échec :', e.message));
  }
});
