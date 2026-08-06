import { getSharedReport } from '@/lib/share-server';
import { renderPng, svgCard } from '@/lib/og/render';
import { hostLabel, scoreBand } from '@/lib/utils';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

const BAND_COLOR: Record<string, string> = {
  good: '#2F9E5F',
  'needs-work': '#D9930B',
  poor: '#C8453A',
};
const CAT_LABEL: Record<string, string> = {
  performance: 'Performance',
  accessibility: 'Accessibility',
  seo: 'SEO',
};

/** Dynamic Open Graph card for a shared report (served at /r/{id}/og). */
export async function GET(_request: Request, { params }: { params: { id: string } }) {
  const shared = await getSharedReport(params.id).catch(() => null);
  const host = shared ? hostLabel(shared.url) : 'litmus';
  const scores = shared
    ? shared.report.scores
    : [
        { category: 'performance', score: 0, contributions: [] },
        { category: 'accessibility', score: 0, contributions: [] },
        { category: 'seo', score: 0, contributions: [] },
      ];

  const png = await renderPng(
    <div
      style={{
        width: '100%',
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        background: '#0C1110',
        color: '#E6EDEB',
        padding: '64px',
        fontFamily: 'sans-serif',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
        <div
          style={{
            display: 'flex',
            width: '44px',
            height: '44px',
            borderRadius: '10px',
            background: '#2DD4BF',
          }}
        />
        <div style={{ display: 'flex', fontSize: '34px', fontWeight: 700 }}>Litmus</div>
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', marginTop: '44px', flex: 1 }}>
        <div style={{ display: 'flex', fontSize: '28px', color: '#8B9A96' }}>Website audit</div>
        <div style={{ display: 'flex', fontSize: '64px', fontWeight: 700, marginTop: '8px' }}>
          {host}
        </div>
      </div>
      <div style={{ display: 'flex', gap: '24px' }}>
        {scores.map((s) => (
          <div
            key={s.category}
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              width: '330px',
              height: '150px',
              borderRadius: '16px',
              border: '1px solid #283330',
              background: '#141A19',
            }}
          >
            <div
              style={{
                display: 'flex',
                fontSize: '72px',
                fontWeight: 700,
                color: BAND_COLOR[scoreBand(s.score)],
              }}
            >
              {s.score}
            </div>
            <div style={{ display: 'flex', fontSize: '22px', color: '#8B9A96' }}>
              {CAT_LABEL[s.category] ?? s.category}
            </div>
          </div>
        ))}
      </div>
    </div>,
  );

  return (
    png ??
    svgCard({
      title: host,
      subtitle: 'Website audit',
      scores: scores.map((s) => ({
        label: CAT_LABEL[s.category] ?? s.category,
        score: s.score,
        color: BAND_COLOR[scoreBand(s.score)] ?? '#E6EDEB',
      })),
    })
  );
}
