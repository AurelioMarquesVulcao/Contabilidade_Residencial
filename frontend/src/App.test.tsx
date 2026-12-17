import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';

beforeEach(() => { window.history.replaceState(null, '', '#enviar'); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); window.history.replaceState(null, '', '/'); });

describe('tela de upload', () => {
  it('seleciona imagem e PDF e mostra nome e tamanho', async () => {
    const user = userEvent.setup(); render(<App />);
    const input = screen.getByLabelText('Selecionar imagens ou PDFs');
    await user.upload(input, [new File(['abc'], 'recibo.jpg', { type: 'image/jpeg' }), new File(['pdf'], 'conta.pdf', { type: 'application/pdf' })]);
    expect(screen.getByText('recibo.jpg')).toBeInTheDocument(); expect(screen.getByText('conta.pdf')).toBeInTheDocument();
    expect(screen.getAllByText('1 KB')).toHaveLength(2); expect(screen.getByRole('button', { name: /Enviar 2 arquivos/i })).toBeEnabled();
  });
  it('aceita arquivos por drag-and-drop e remove um item', () => {
    render(<App />); const zone = screen.getByText('Arraste seus arquivos para cá').parentElement!;
    fireEvent.drop(zone, { dataTransfer: { files: [new File(['content'], 'foto.png', { type: 'image/png' })] } });
    expect(screen.getByText('foto.png')).toBeInTheDocument(); fireEvent.click(screen.getByRole('button', { name: 'Remover foto.png' }));
    expect(screen.queryByText('foto.png')).not.toBeInTheDocument();
  });
  it('envia cada arquivo como FormData e mostra confirmação', async () => {
    let nextUpload = 0;
    const fetchMock = vi.fn(async (url: string | URL | Request, _init?: RequestInit) => String(url) === '/api/uploads'
      ? { ok: true, status: 201, json: async () => ({ files: [{ id: `upload-${++nextUpload}` }] }) }
      : { ok: true, status: 200, json: async () => ({ status: 'processed', warnings: [] }) });
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup(); render(<App />);
    await user.upload(screen.getByLabelText('Selecionar imagens ou PDFs'), [new File(['a'], 'a.jpg', { type: 'image/jpeg' }), new File(['b'], 'b.pdf', { type: 'application/pdf' })]);
    await user.click(screen.getByRole('button', { name: /Enviar 2 arquivos/i }));
    await waitFor(() => expect(screen.getByText('Envio concluído. Veja o status da análise em cada arquivo.')).toBeInTheDocument());
    expect(fetchMock).toHaveBeenCalledTimes(4);
    const uploadCalls = fetchMock.mock.calls.filter(([url]) => String(url) === '/api/uploads');
    expect(uploadCalls).toHaveLength(2);
    for (const [, init] of uploadCalls) { expect(init?.method).toBe('POST'); expect(init?.body).toBeInstanceOf(FormData); expect((init?.body as FormData).has('files')).toBe(true); }
    expect(fetchMock.mock.calls.filter(([url]) => String(url).startsWith('/api/processing/'))).toHaveLength(2);
    expect(screen.getAllByLabelText('Enviado')).toHaveLength(2);
  });
  it('mantém falha por arquivo e permite tentar novamente', async () => {
    const uploadResponse = { ok: true, status: 201, json: async () => ({ files: [{ id: 'upload-retry' }] }) };
    const processingResponse = { ok: true, status: 200, json: async () => ({ status: 'processed', warnings: [] }) };
    const fetchMock = vi.fn().mockRejectedValueOnce(new Error('Servidor indisponível')).mockResolvedValueOnce(uploadResponse).mockResolvedValueOnce(processingResponse); vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup(); render(<App />);
    await user.upload(screen.getByLabelText('Selecionar imagens ou PDFs'), new File(['a'], 'recibo.jpg', { type: 'image/jpeg' }));
    await user.click(screen.getByRole('button', { name: /Enviar 1 arquivo/i })); expect(await screen.findByText('Servidor indisponível')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Enviar 1 arquivo/i })); expect(await screen.findByText('Envio concluído. Veja o status da análise em cada arquivo.')).toBeInTheDocument();
  });
  it('ignora tipos não suportados', async () => {
    render(<App />);
    fireEvent.change(screen.getByLabelText('Selecionar imagens ou PDFs'), { target: { files: [new File(['script'], 'dados.csv', { type: 'text/csv' })] } });
    expect(screen.queryByText('dados.csv')).not.toBeInTheDocument(); expect(screen.getByRole('status')).toHaveTextContent('1 arquivo(s) ignorado(s)');
  });

  it('navega entre upload, gastos e insights', async () => {
    const fetchMock = vi.fn(async (url: string | URL | Request) => ({
      ok: true,
      json: async () => String(url).startsWith('/api/expenses')
        ? { items: [] }
        : { currency: 'BRL', month: '2026-12', total: 0, count: 0, average: 0, by_merchant: [], reconciliation: { matched: 0, unmatched: 0, unknown: 0 } },
    }));
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup(); render(<App />);
    await user.click(screen.getByRole('button', { name: 'Gastos' }));
    expect(await screen.findByText('Nenhum gasto encontrado')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Insights' }));
    expect(await screen.findByText('Nenhum gasto neste mês')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Enviar' }));
    expect(screen.getByText('Envie seus')).toBeInTheDocument();
  });
});
