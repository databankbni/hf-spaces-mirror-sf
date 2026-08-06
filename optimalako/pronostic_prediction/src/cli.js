#!/usr/bin/env node
import { config, requireToken } from './config.js';
import { teamJourney, matchup, upcomingMatches } from './stats.js';
import { calibrationReport } from './verify.js';

const [, , cmd, ...args] = process.argv;

function printJourney(j) {
  console.log(`\n=== ${j.team.name} (${j.team.tla ?? ''}) — ${j.agg.played} matchs, forme ${j.agg.form || '—'} ===`);
  console.log(`${j.agg.wins}V ${j.agg.draws}N ${j.agg.losses}D | buts ${j.agg.goalsFor}-${j.agg.goalsAgainst} | clean sheets: ${j.agg.cleanSheets} | marque à chaque match: ${j.agg.scoredEveryMatch ? 'oui' : 'non'}`);
  for (const m of j.journey) {
    console.log(`  ${m.date.slice(0, 10)}  ${m.result}  ${m.score.padEnd(14)} vs ${m.opponent}  [${m.stage}]`);
  }
  if (j.scorers.length) {
    console.log('  Buteurs :', j.scorers.map((s) => `${s.player_name} (${s.goals})`).join(', '));
  }
}

switch (cmd) {
  case 'sync': {
    requireToken();
    const { sync } = await import('./sync.js');
    await sync();
    break;
  }
  case 'upcoming': {
    for (const m of await upcomingMatches(Number(args[0]) || 10)) {
      console.log(`${m.utc_date.toISOString()}  ${m.home} - ${m.away}  [${m.stage}] #${m.id}`);
    }
    break;
  }
  case 'stats': {
    if (!args[0]) { console.error('Usage: cli.js stats <équipe> [date-limite ISO]'); process.exit(1); }
    printJourney(await teamJourney(args[0], args[1] ?? null));
    break;
  }
  case 'matchup': {
    if (args.length < 2) { console.error('Usage: cli.js matchup <équipeA> <équipeB> [--json]'); process.exit(1); }
    const dossier = await matchup(args[0], args[1]);
    if (args.includes('--json')) {
      console.log(JSON.stringify(dossier, null, 2));
    } else {
      if (dossier.match) {
        console.log(`Match #${dossier.match.id} — ${dossier.match.date} [${dossier.match.stage}] (${dossier.match.status})`);
      } else {
        console.log('Aucun affrontement direct trouvé dans la compétition.');
      }
      printJourney(dossier.teamA);
      printJourney(dossier.teamB);
    }
    break;
  }
  case 'predict': {
    if (args.length < 2) { console.error('Usage: cli.js predict <équipeA> <équipeB>'); process.exit(1); }
    const { predictMatch } = await import('./predict.js');
    const out = await predictMatch(args[0], args[1]);
    console.log(`\nMatch #${out.match.id} — ${out.match.date} [${out.match.stage}]`);
    console.log(`\nAnalyse : ${out.analyse}\n`);
    for (const p of out.predictions) {
      console.log(`  [${p.tier === 'premium' ? 'PREMIUM' : 'gratuit'}] ${p.type} = ${p.value}  (pastille: ${p.confidence})`);
      console.log(`     → ${p.raison}`);
    }
    console.log('\nPrédictions enregistrées (non verrouillées). Au coup d\'envoi : cli.js lock ' + out.match.id);
    console.log('Rappel : prédictions basées sur l\'analyse des performances — jamais garanties.');
    break;
  }
  case 'lock': {
    if (!args[0]) { console.error('Usage: cli.js lock <matchId>'); process.exit(1); }
    const { lockMatch } = await import('./predict.js');
    console.log(`${await lockMatch(Number(args[0]))} prédiction(s) verrouillée(s).`);
    break;
  }
  case 'auto': {
    requireToken();
    const { auto } = await import('./auto.js');
    await auto();
    break;
  }
  case 'verify': {
    requireToken();
    const { verifyPending } = await import('./verify.js');
    await verifyPending();
    break;
  }
  case 'calibration': {
    console.table(await calibrationReport());
    break;
  }
  case undefined:
  default:
    console.log(`Pipeline Coupe du monde 2026 (compétition: ${config.competition})

Commandes :
  sync                          Synchronise équipes, matchs, buteurs (2 appels API)
  upcoming [n]                  Prochains matchs
  stats <équipe> [date]         Parcours d'une équipe (figé avant [date] si fournie)
  matchup <A> <B> [--json]      Dossier d'affrontement (input des agents de prédiction)
  predict <A> <B>               Prédiction complète via agents Gemini (2 analystes + synthèse)
  lock <matchId>                Verrouille les prédictions au coup d'envoi
  verify                        Vérifie les prédictions verrouillées (H+110min)
  calibration                   Taux de réussite par type de pari et pastille`);
}

process.exit(0); // le pool Postgres maintiendrait le process ouvert sinon
