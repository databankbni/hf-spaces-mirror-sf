export async function httpFetch(url: string, opts: any = {}): Promise<{ ok: boolean; status: number; text: string; headers: Headers }> {
  try {
    const r = await fetch(url, { ...opts, signal: opts.timeout ? AbortSignal.timeout(opts.timeout) : undefined });
    const text = await r.text();
    return { ok: r.ok, status: r.status, text, headers: r.headers };
  } catch (e: any) { return { ok: false, status: 0, text: e.message, headers: new Headers() }; }
}