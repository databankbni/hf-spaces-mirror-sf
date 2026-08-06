/**
 * Manual Phase 4 verification: run the full orchestrator against a live URL and
 * print the transparent scores + every explained check.
 *
 *   npx tsx scripts/verify-report.ts [url]
 */
import { runTest, isRunError } from '@/lib/testing/index';

const url = process.argv[2] ?? 'https://example.com';

const ICON: Record<string, string> = { pass: '✅', warn: '⚠️ ', fail: '❌' };

async function main(): Promise<void> {
  console.log(`▶ Full test of ${url} …\n`);
  const { report, hasDynamicFailure, artifacts } = await runTest(url);

  console.log(`final URL  : ${report.meta.finalUrl} (HTTP ${report.meta.statusCode})`);
  console.log(`duration   : ${report.meta.durationMs} ms`);
  console.log(`video      : ${artifacts.videoPath ? 'recorded' : 'none'}`);
  console.log(`dynamicFail: ${hasDynamicFailure}\n`);

  console.log('— scores —');
  for (const s of report.scores) {
    console.log(`  ${s.category.padEnd(14)} ${String(s.score).padStart(3)}/100`);
  }

  for (const category of ['performance', 'accessibility', 'seo'] as const) {
    console.log(`\n— ${category} checks —`);
    for (const check of report.checks.filter((c) => c.category === category)) {
      const watch = check.videoTimestampMs !== undefined ? ` ▶ @${check.videoTimestampMs}ms` : '';
      const value = check.measuredValue ? ` [${check.measuredValue}]` : '';
      console.log(`  ${ICON[check.status] ?? '?'} ${check.id.padEnd(22)}${value}${watch}`);
    }
  }
  console.log('\n✅ Full report produced from real measurements.');
}

main().catch((error) => {
  if (isRunError(error)) console.error(`\n❌ RunError[${error.code}]: ${error.message}`);
  else console.error('\n❌ Unexpected failure:', error);
  process.exit(1);
});
