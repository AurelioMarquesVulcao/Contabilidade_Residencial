import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import InsightsPage from './InsightsPage';

const report = { currency: 'BRL', month: '2026-11', total: 1200, count: 3, average: 400, by_merchant: [{ merchant: 'Mercado Central', total: 800, count: 2 }, { merchant: 'Farmácia', total: 400, count: 1 }], reconciliation: { matched: 2, unmatched: 1, unknown: 0 } };
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('InsightsPage', () => {
  it('carrega resumo, comerciantes e reconciliação e consulta mês selecionado', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => report }); vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup(); render(<InsightsPage />);
    expect(await screen.findByText(/1\.200,00/)).toBeInTheDocument();
    expect(screen.getByText('Mercado Central')).toBeInTheDocument(); expect(screen.getByText('Farmácia')).toBeInTheDocument(); expect(screen.getByText('Conciliadas')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(expect.stringMatching(/^\/api\/insights\?month=\d{4}-\d{2}$/), expect.objectContaining({ signal: expect.any(AbortSignal) }));
    const month = screen.getByLabelText('Selecionar mês'); await user.clear(month); await user.type(month, '2026-10');
    await waitFor(() => expect(fetchMock).toHaveBeenLastCalledWith('/api/insights?month=2026-10', expect.objectContaining({ signal: expect.any(AbortSignal) })));
  });
  it('mostra estado vazio sem despesas', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ...report, count: 0, total: 0, average: 0, by_merchant: [] }) })); render(<InsightsPage />);
    expect(await screen.findByText('Nenhum gasto neste mês')).toBeInTheDocument();
  });
  it('mostra estado de erro', async () => { vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 500 })); render(<InsightsPage />); expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível carregar os insights'); });
  it('mostra estado de carregamento', () => { vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {}))); render(<InsightsPage />); expect(screen.getByRole('status')).toHaveTextContent('Carregando insights'); });
});
