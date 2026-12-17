import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PricesPage } from './ReceiptPages';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it('busca produtos e categorias e mostra o histórico', async () => {
  const fetchMock = vi.fn(async (url: string | URL | Request) => {
    const search = new URL(String(url), 'http://localhost').searchParams;
    const found = search.get('q') ? [{ id: '1', name: 'Tomate', category: 'Hortifruti', unit: 'KG', offers: [{ company: 'Mercado', date: '2026-12-15', unit_price: '4.50', receipt_key: 'abc' }] }] : [];
    return { ok: true, json: async () => ({ items: found, categories: ['Hortifruti'], total: found.length }) };
  });
  vi.stubGlobal('fetch', fetchMock);
  const user = userEvent.setup();
  render(<PricesPage openReceipt={() => {}} />);
  await screen.findByText('Nenhum resultado');
  await user.type(screen.getByRole('searchbox', { name: 'Buscar produto ou categoria' }), 'Tomate');
  expect(await screen.findByRole('button', { name: /Tomate/ })).toBeInTheDocument();
  expect(screen.getByText('Menor observado')).toBeInTheDocument();
  await user.selectOptions(screen.getByRole('combobox', { name: 'Categoria' }), 'Hortifruti');
  await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => String(url).includes('category=Hortifruti'))).toBe(true));
});
