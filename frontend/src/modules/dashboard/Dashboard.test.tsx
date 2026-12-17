import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from '../../App';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/'); });

it('mostra resumo e abre a nota pelo endereço', async () => {
  window.history.replaceState(null, '', '/');
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request) => ({
    ok: true,
    json: async () => String(url).startsWith('/api/insights')
      ? { total: 104.44, count: 1, average: 104.44, currency: 'BRL', by_merchant: [{ merchant: 'Mercado', total: 104.44, count: 1 }] }
      : String(url).startsWith('/api/receipts/') ? { key: 'abc', receipt: null } : { items: [{ key: 'abc', company: 'Mercado', date: '2026-12-15', total: '104.44' }], has_more: false }
  })));
  render(<App />);
  expect(await screen.findByText('Notas fiscais recentes')).toBeInTheDocument();
  expect(screen.getAllByText(/104,44/).length).toBeGreaterThan(0);
  await userEvent.click(screen.getByRole('button', { name: /Mercado.*15\/12\/2026/ }));
  expect(window.location.hash).toBe('#notas/abc');
});
