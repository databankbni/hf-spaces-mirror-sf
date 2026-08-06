import path from 'node:path';
import { fileURLToPath } from 'node:url';
import dotenv from 'dotenv';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');

dotenv.config({ path: path.join(ROOT, '.env') });

export const config = {
  root: ROOT,
  dbPath: process.env.DB_PATH || path.join(ROOT, 'data', 'pronostics.db'),
  apiBase: 'https://api.football-data.org/v4',
  apiToken: process.env.FOOTBALL_DATA_TOKEN || '',
  // Code compétition football-data.org : WC = FIFA World Cup
  competition: process.env.COMPETITION || 'WC',
  // Free tier = 10 appels/minute → 6,5s entre deux appels pour garder de la marge
  apiMinIntervalMs: 6500,
  databaseUrl: process.env.DATABASE_URL || '',
  geminiKey: process.env.GEMINI_API_KEY || '',
  geminiModel: process.env.GEMINI_MODEL || 'gemini-3.5-flash',
  // Le grounding Google Search n'est pas ouvert sur 3.5-flash en free tier,
  // mais l'est sur 2.5-flash (500 recherches/jour)
  geminiSearchModel: process.env.GEMINI_SEARCH_MODEL || 'gemini-2.5-flash',
};

export function requireToken() {
  if (!config.apiToken) {
    console.error(
      [
        'FOOTBALL_DATA_TOKEN manquant.',
        '',
        '1. Inscription gratuite (2 min) : https://www.football-data.org/client/register',
        '2. Le token arrive par email',
        '3. Copie .env.example vers .env et colle le token dedans',
        '',
        'En attendant : `npm run demo` fait tourner le pipeline sur des données d\'exemple.',
      ].join('\n')
    );
    process.exit(1);
  }
}
