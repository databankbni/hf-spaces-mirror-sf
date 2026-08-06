/**
 * Verify device emulation + live preview frames straight from the runner.
 *   npx tsx scripts/verify-mobile.ts [url] [desktop|mobile]
 */
import { runSession } from '@/lib/testing/runner';
import { isRunError } from '@/lib/testing/run-error';

const url = process.argv[2] ?? 'https://example.com';
const device = process.argv[3] === 'mobile' ? 'mobile' : 'desktop';

async function main(): Promise<void> {
  console.log(`▶ ${device} run of ${url} …\n`);
  let frames = 0;
  let firstFrameMs = -1;
  const a = await runSession(url, {
    device,
    onFrame: (f) => {
      frames += 1;
      if (firstFrameMs < 0) firstFrameMs = f.timestampMs;
    },
  });

  console.log('device          :', a.device);
  console.log('viewport        :', `${a.viewport.width}×${a.viewport.height}`);
  console.log('preview frames  :', frames, firstFrameMs >= 0 ? `(first @ ${firstFrameMs}ms)` : '');
  console.log(
    'tap targets     :',
    a.accessibility.tapTargetCount,
    `(${a.accessibility.smallTapTargets.length} small)`,
  );
  console.log('pwa manifest    :', a.seo.hasManifest);
  console.log('pwa serviceWkr  :', a.seo.hasServiceWorker);
  console.log('pwa themeColor  :', a.seo.themeColor);
  console.log('lcp             :', a.performance.lcp, 'ms');
  console.log('video           :', a.videoPath ? 'recorded' : 'none');

  if (frames === 0) throw new Error('no live preview frames were streamed');
  if (a.device !== device) throw new Error('device mismatch');
  console.log('\n✅ device emulation + live preview frames verified.');
}

main().catch((error) => {
  if (isRunError(error)) console.error(`\n❌ RunError[${error.code}]: ${error.message}`);
  else console.error('\n❌', error);
  process.exit(1);
});
