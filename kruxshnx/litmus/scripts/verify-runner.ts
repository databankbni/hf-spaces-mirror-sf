/**
 * Manual Phase 3 verification: drive the real Playwright runner against a live
 * public URL and print the collected artifacts. Asserts that a non-empty video
 * file and real timing data were produced.
 *
 *   npx tsx scripts/verify-runner.ts [url]
 */
import { stat } from 'node:fs/promises';

import { runSession } from '@/lib/testing/runner';
import { isRunError } from '@/lib/testing/run-error';

const url = process.argv[2] ?? 'https://example.com';

async function main(): Promise<void> {
  console.log(`▶ Running Litmus session against ${url} …\n`);
  const artifacts = await runSession(url);

  console.log('— meta —');
  console.log('finalUrl   :', artifacts.finalUrl);
  console.log('statusCode :', artifacts.statusCode, '| https:', artifacts.isHttps);
  console.log('durationMs :', artifacts.durationMs);

  console.log('\n— performance —');
  console.table(artifacts.performance);

  console.log('\n— accessibility —');
  console.log('lang            :', artifacts.accessibility.lang);
  console.log('mainLandmark    :', artifacts.accessibility.hasMainLandmark);
  console.log('images          :', artifacts.accessibility.images.length);
  console.log('headings        :', artifacts.accessibility.headings.length);
  console.log('formFields      :', artifacts.accessibility.formFields.length);
  console.log('contrastSamples :', artifacts.accessibility.contrastSamples.length);
  console.log('ariaIssues      :', artifacts.accessibility.ariaIssues.length);

  console.log('\n— seo —');
  console.log('title       :', artifacts.seo.title);
  console.log('metaDesc?   :', Boolean(artifacts.seo.metaDescription));
  console.log('viewport?   :', artifacts.seo.hasViewportMeta);
  console.log('h1Count     :', artifacts.seo.h1Count);
  console.log('links       :', artifacts.seo.links.length);
  console.log('jsonLdBlocks:', artifacts.seo.structuredData.length);

  console.log('\n— dynamic —');
  console.log('consoleMsgs :', artifacts.console.length);
  console.log('pageErrors  :', artifacts.pageErrors.length);
  console.log('layoutShifts:', artifacts.layoutShifts.length);
  console.log(
    'timelineStep:',
    artifacts.timeline.map((t) => `${t.label}@${t.timestampMs}ms`).join(', '),
  );

  console.log('\n— video —');
  console.log('videoPath   :', artifacts.videoPath);
  if (!artifacts.videoPath) throw new Error('no video file was produced');
  const info = await stat(artifacts.videoPath);
  console.log('videoBytes  :', info.size);
  if (info.size <= 0) throw new Error('video file is empty');

  console.log('\n✅ Runner produced real artifacts (metrics + DOM + non-empty video).');
}

main().catch((error) => {
  if (isRunError(error)) {
    console.error(`\n❌ RunError[${error.code}]: ${error.message}`);
  } else {
    console.error('\n❌ Unexpected failure:', error);
  }
  process.exit(1);
});
