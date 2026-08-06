import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { UrlBar } from '@/components/url-bar';

describe('UrlBar', () => {
  it('rejects invalid input with an inline error and does not submit', async () => {
    const onSubmit = vi.fn();
    render(<UrlBar onSubmit={onSubmit} pending={false} />);
    await userEvent.type(screen.getByLabelText(/website url/i), 'not a url');
    await userEvent.click(screen.getByRole('button', { name: /run tests/i }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole('alert')).toBeInTheDocument();
  });

  it('normalises a bare host and submits a canonical URL', async () => {
    const onSubmit = vi.fn();
    render(<UrlBar onSubmit={onSubmit} pending={false} />);
    await userEvent.type(screen.getByLabelText(/website url/i), 'example.com');
    await userEvent.click(screen.getByRole('button', { name: /run tests/i }));
    expect(onSubmit).toHaveBeenCalledWith('https://example.com/');
  });

  it('disables the input while a run is pending', () => {
    render(<UrlBar onSubmit={vi.fn()} pending />);
    expect(screen.getByLabelText(/website url/i)).toBeDisabled();
  });
});
