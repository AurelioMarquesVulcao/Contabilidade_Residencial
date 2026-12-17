import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import RecordsPage from './RecordsPage';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const expense = {
  id: 'purchase-1', merchant: 'Mercado Central', amount: 120, currency: 'BRL', purchase_date: '2026-12-01', created_at: '2026-12-01T12:00:00Z',
  document: null,
  payments: [{ method: 'Cartão', amount: 70, raw_label: 'crédito' }, { method: 'Dinheiro', amount: 50, raw_label: 'cash' }],
  reconciliation: { payments_total: 120, matches: [{ id: 'match-1' }] },
};

describe('RecordsPage', () => {
  it('busca despesas e exibe gasto uma vez com pagamentos associados', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ items: [expense] }) });
    vi.stubGlobal('fetch', fetchMock);
    render(<RecordsPage />);

    expect(screen.getByRole('status')).toHaveTextContent('Carregando gastos');
    expect(await screen.findByText('Mercado Central')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('/api/expenses?limit=100&offset=0', expect.any(Object));
    expect(screen.getByText('Conciliado')).toBeInTheDocument();
    expect(screen.getByText('Valor do gasto').nextElementSibling).toHaveTextContent('R$ 120,00');
    expect(screen.getByText('Pagamentos associados')).toBeInTheDocument();
    expect(screen.getByText('Cartão').nextElementSibling).toHaveTextContent('R$ 70,00');
    expect(screen.getByText('Dinheiro').nextElementSibling).toHaveTextContent('R$ 50,00');
    expect(screen.getAllByText('R$ 120,00')).toHaveLength(1);
  });

  it('apresenta estado vazio', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ items: [] }) }));
    render(<RecordsPage />);
    expect(await screen.findByText('Nenhum gasto encontrado')).toBeInTheDocument();
  });

  it('apresenta erro de consulta', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false }));
    render(<RecordsPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Não foi possível carregar os gastos');
  });

  it('marca como pendente quando os pagamentos não conciliam com o total', async () => {
    const pending = { ...expense, reconciliation: { payments_total: 70, matches: [{ id: 'match-1' }] } };
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ items: [pending] }) }));
    render(<RecordsPage />);
    expect(await screen.findByText('Pendente')).toBeInTheDocument();
  });

  it('mostra se subtotal menos desconto corresponde ao total líquido', async () => {
    const invoice = { ...expense, document: { document_type: 'nota_fiscal', status: 'processed', warnings: [], upload_id: 'up-1', gross_amount: '100.00', discount_amount: '10.00', discount_validation: true } };
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ items: [invoice] }) }));
    render(<RecordsPage />);
    expect(await screen.findByText(/desconto validado/)).toBeInTheDocument();
    expect(screen.getByText(/Subtotal R\$ 100,00 · desconto R\$ 10,00/)).toBeInTheDocument();
  });
});
