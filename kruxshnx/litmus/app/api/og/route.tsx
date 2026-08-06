import { renderPng, svgCard } from '@/lib/og/render';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

/** Branded Open Graph card for the landing page (served at /api/og). */
export async function GET() {
  const png = await renderPng(
    <div
      style={{
        width: '100%',
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        background: '#0C1110',
        color: '#E6EDEB',
        padding: '80px',
        fontFamily: 'sans-serif',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '18px' }}>
        <div
          style={{
            display: 'flex',
            width: '52px',
            height: '52px',
            borderRadius: '12px',
            background: '#2DD4BF',
          }}
        />
        <div style={{ display: 'flex', fontSize: '40px', fontWeight: 700 }}>Litmus</div>
      </div>
      <div
        style={{
          display: 'flex',
          fontSize: '70px',
          fontWeight: 700,
          marginTop: '40px',
          maxWidth: '900px',
        }}
      >
        Test your website like a pro.
      </div>
      <div
        style={{
          display: 'flex',
          fontSize: '30px',
          color: '#8B9A96',
          marginTop: '24px',
          maxWidth: '860px',
        }}
      >
        Real performance, accessibility & SEO checks — with a video of exactly what happened.
      </div>
    </div>,
  );

  return (
    png ??
    svgCard({
      title: 'Test your website like a pro.',
      subtitle: 'Real performance, accessibility & SEO checks',
    })
  );
}
