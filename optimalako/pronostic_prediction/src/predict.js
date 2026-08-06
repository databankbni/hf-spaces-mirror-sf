import { getDb } from './db.js';
import { matchup } from './stats.js';
import { ask, parseJson } from './llm.js';

// Brique 2 : reproduit la méthode validée à la main (Argentine-Égypte, Suisse-Colombie) —
// deux analystes en parallèle (un par équipe, aveugles l'un à l'autre, avec recherche
// web) + un synthétiseur qui croise et produit des prédictions typées.

const ANALYST_SYSTEM = `Tu es analyste football pour une plateforme de pronostics.
Tu produis un rapport factuel et sourcé, jamais de pronostic.
RÈGLE ABSOLUE : ne rapporte RIEN sur le match à venir mentionné (ni cote, ni pronostic
de presse, ni déroulement s'il a commencé) — uniquement les données antérieures.`;

function analystPrompt(teamJourney, opponentName, matchDate) {
  return `Coupe du monde 2026. L'équipe ${teamJourney.team.name} affronte ${opponentName} le ${matchDate}.

Voici son parcours vérifié dans le tournoi (source officielle) :
${JSON.stringify(teamJourney, null, 2)}

Complète ce dossier par une recherche web sur les points que les chiffres ne montrent pas :
- blessures, suspensions, incertitudes AVANT ce match (cherche les infos les plus récentes)
- forme des joueurs clés, révélations du tournoi
- système de jeu et style (bloc bas ? possession ? transitions ?)
- qualité réelle des adversaires rencontrés (pour pondérer les stats)
- tendances : l'équipe encaisse-t-elle en fin de match ? finition clinique ou gâchis ?

Rapport en français, structuré, factuel.`;
}

const SYNTH_SYSTEM = `Tu es le synthétiseur d'une plateforme de pronostics football.
Tu croises deux rapports d'analystes et les données officielles pour produire des
prédictions CALIBRÉES. Leçons de calibration acquises :
- pondérer par la qualité des adversaires (des stats gonflées contre des faibles ne valent rien)
- les tendances récentes pèsent plus que les moyennes du tournoi
- un forfait de dernière minute d'un joueur clé change tout
- une équipe qui marque à chaque match marque probablement encore ; zéro clean sheet = but probable encaissé
- vérifié le 07/07 (Suisse-Colombie 0-0, prédit 1-2) : quand les DEUX équipes perdent des
  attaquants clés et que les DEUX défenses sont en forme, le 0-0 et la prolongation sont
  des scénarios de premier plan en phase à élimination directe — ne pas les écarter par
  réflexe "il y aura forcément des buts"
Tu réponds UNIQUEMENT en JSON valide.`;

function synthPrompt(dossier, reportA, reportB) {
  return `Match : ${dossier.teamA.team.name} - ${dossier.teamB.team.name}, ${dossier.match.stage}, le ${dossier.match.date}.
${dossier.teamA.team.name} joue "domicile" au sens du tableau.

DONNÉES OFFICIELLES (parcours figés avant ce match) :
${JSON.stringify({ teamA: dossier.teamA.agg, teamB: dossier.teamB.agg }, null, 2)}

RAPPORT ANALYSTE ${dossier.teamA.team.name} :
${reportA}

RAPPORT ANALYSTE ${dossier.teamB.team.name} :
${reportB}

Produis ce JSON exactement :
{
  "analyse": "3-5 phrases : le croisement des deux dossiers, les signaux décisifs",
  "predictions": [
    {"type": "winner", "value": "domicile|exterieur|nul", "confidence": "safe|medium|risky", "tier": "free", "raison": "1 phrase"},
    {"type": "over_1_5", "value": "oui|non", "confidence": "...", "tier": "free", "raison": "..."},
    {"type": "over_2_5", "value": "oui|non", "confidence": "...", "tier": "free", "raison": "..."},
    {"type": "scorer", "value": "Nom du joueur", "confidence": "...", "tier": "free", "raison": "..."},
    {"type": "exact_score", "value": "X-Y", "confidence": "...", "tier": "premium", "raison": "..."}
  ]
}
"winner" = vainqueur sur 90 minutes (nul possible même en phase finale).
"exact_score" = score après 90 min (ou 120 si tu anticipes une prolongation, précise-le en raison).
Cohérence obligatoire entre exact_score et les over/under.`;
}

export async function predictMatch(queryA, queryB) {
  const dossier = await matchup(queryA, queryB);
  if (!dossier.match) throw new Error('Aucun affrontement trouvé entre ces deux équipes.');
  if (dossier.match.status === 'FINISHED') {
    throw new Error('Ce match est déjà terminé — on ne prédit pas le passé.');
  }

  const { teamA, teamB } = dossier;
  console.log(`Analyse en parallèle : ${teamA.team.name} et ${teamB.team.name}…`);

  const [reportA, reportB] = await Promise.all([
    ask({
      system: ANALYST_SYSTEM, useSearch: true,
      prompt: analystPrompt(teamA, teamB.team.name, dossier.match.date),
    }),
    ask({
      system: ANALYST_SYSTEM, useSearch: true,
      prompt: analystPrompt(teamB, teamA.team.name, dossier.match.date),
    }),
  ]);

  console.log('Synthèse…');
  const raw = await ask({
    system: SYNTH_SYSTEM, json: true,
    prompt: synthPrompt(dossier, reportA, reportB),
  });
  const result = parseJson(raw);

  const db = await getDb();
  for (const p of result.predictions) {
    await db.query(
      `INSERT INTO predictions (match_id, type, value, confidence, tier, created_at)
       VALUES ($1, $2, $3, $4, $5, now())`,
      [dossier.match.id, p.type, p.value, p.confidence, p.tier ?? 'free']
    );
  }

  return { match: dossier.match, ...result, reports: { [teamA.team.name]: reportA, [teamB.team.name]: reportB } };
}

// Verrouillage au coup d'envoi : après ça, plus aucune modification possible
export async function lockMatch(matchId) {
  const db = await getDb();
  const r = await db.query(
    `UPDATE predictions SET locked_at = now()
     WHERE match_id = $1 AND locked_at IS NULL`,
    [matchId]
  );
  return r.rowCount;
}
