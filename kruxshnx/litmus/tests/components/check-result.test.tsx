import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import type { CheckResult } from '@/lib/testing/types';
import { CheckResultRow } from '@/components/check-result';

const dynamicFail: CheckResult = {
  id: 'perf/cls',
  category: 'performance',
  status: 'fail',
  severity: 'error',
  title: 'Cumulative Layout Shift',
  explanation: 'Content moved during load.',
  measuredValue: '0.3',
  threshold: '< 0.1',
  evidence: 'div.hero',
  videoTimestampMs: 1200,
};

describe('CheckResultRow', () => {
  it('renders the title, fail badge, measured value, threshold and evidence', () => {
    render(<CheckResultRow check={dynamicFail} />);
    expect(screen.getByText('Cumulative Layout Shift')).toBeInTheDocument();
    expect(screen.getByText('Fail')).toBeInTheDocument();
    expect(screen.getByText('0.3')).toBeInTheDocument();
    expect(screen.getByText('< 0.1')).toBeInTheDocument();
    expect(screen.getByText('div.hero')).toBeInTheDocument();
  });

  it('shows a ▶ Watch button for a dynamic failure and seeks on click', async () => {
    const onWatch = vi.fn();
    render(<CheckResultRow check={dynamicFail} onWatch={onWatch} />);
    await userEvent.click(screen.getByRole('button', { name: /watch/i }));
    expect(onWatch).toHaveBeenCalledWith(1200);
  });

  it('omits the Watch button for a static check (no video moment)', () => {
    const staticCheck: CheckResult = {
      ...dynamicFail,
      id: 'a11y/img-alt',
      videoTimestampMs: undefined,
    };
    render(<CheckResultRow check={staticCheck} onWatch={vi.fn()} />);
    expect(screen.queryByRole('button', { name: /watch/i })).toBeNull();
  });
});
