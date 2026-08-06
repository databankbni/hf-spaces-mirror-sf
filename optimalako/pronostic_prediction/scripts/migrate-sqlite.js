// Migration one-shot : copie les prédictions (et leur historique de verdicts)
// de l'ancienne base SQLite locale vers Postgres. Les équipes/matchs/buteurs
// sont resynchronisés depuis l'API, pas copiés. Relançable (upsert par id).
import Database from 'better-sqlite3';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { getDb } from '../src/db.js';
import { sync } from '../src/sync.js';

const sqlitePath = process.argv[2] ||
  path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'data', 'pronostics.db');

const sqlite = new Database(sqlitePath, { readonly: true });
const preds = sqlite.prepare('SELECT * FROM predictions ORDER BY id').all();
console.log(`${preds.length} prédictions à migrer depuis ${sqlitePath}`);

const db = await getDb();
console.log('Resynchronisation des matchs depuis l\'API (les prédictions les référencent)…');
await sync();

for (const p of preds) {
  await db.query(
    `INSERT INTO predictions (id, match_id, type, value, confidence, tier,
       created_at, locked_at, outcome, verified_at)
     VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
     ON CONFLICT (id) DO UPDATE SET outcome=EXCLUDED.outcome, verified_at=EXCLUDED.verified_at,
       locked_at=EXCLUDED.locked_at`,
    [p.id, p.match_id, p.type, p.value, p.confidence, p.tier,
     p.created_at, p.locked_at, p.outcome, p.verified_at]
  );
}
// Réaligne la séquence SERIAL après insertion d'ids explicites
await db.query(`SELECT setval(pg_get_serial_sequence('predictions','id'), (SELECT MAX(id) FROM predictions))`);
console.log('Migration terminée.');
process.exit(0);
