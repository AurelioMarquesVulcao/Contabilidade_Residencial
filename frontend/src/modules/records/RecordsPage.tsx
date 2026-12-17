import { useEffect, useState } from 'react';
import './RecordsPage.css';

type MoneyValue = number | string | null;
type Payment = { method: string; amount: MoneyValue; raw_label: string };
type Expense = {
  id: string | number;
  merchant: string;
  amount: MoneyValue;
  currency: string;
  purchase_date: string | null;
  purchase_time?: string | null;
  address?: string | null;
  cnpj?: string | null;
  category?: string | null;
  receipt_key?: string | null;
  created_at: string;
  document: { document_type: string; status: string; warnings: string[]; upload_id: string; gross_amount?: MoneyValue; discount_amount?: MoneyValue; discount_validation?: boolean | null } | null;
  payments: Payment[];
  reconciliation: { payments_total: MoneyValue; matches: boolean | unknown[] | number | null };
};

type ExpenseResponse = { items: Expense[]; has_more?: boolean; next_offset?: number };

function money(amount: MoneyValue, currency: string) {
  const numeric = Number(amount ?? 0);
  try {
    return new Intl.NumberFormat('pt-BR', { style: 'currency', currency }).format(Number.isFinite(numeric) ? numeric : 0);
  } catch {
    return `${currency} ${(Number.isFinite(numeric) ? numeric : 0).toFixed(2)}`;
  }
}

function isReconciled(expense: Expense) {
  const matches = expense.reconciliation?.matches;
  const hasMatch = matches === true || (Array.isArray(matches) && matches.length > 0) || (typeof matches === 'number' && matches > 0);
  return hasMatch && Math.abs(Number(expense.reconciliation?.payments_total ?? 0) - Number(expense.amount ?? 0)) < 0.01;
}

export default function RecordsPage({ openReceipt }: { openReceipt?: (key: string) => void }) {
  const [items, setItems] = useState<Expense[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [hasMore, setHasMore] = useState(false);
  const [nextOffset, setNextOffset] = useState(0);
  const [loadMoreError, setLoadMoreError] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    async function loadExpenses() {
      try {
        const response = await fetch('/api/expenses?limit=100&offset=0', { signal: controller.signal });
        if (!response.ok) throw new Error('Não foi possível carregar os gastos. Tente novamente mais tarde.');
        const data = await response.json() as ExpenseResponse;
        setItems(Array.isArray(data.items) ? data.items : []);
        setHasMore(Boolean(data.has_more));
        setNextOffset(data.next_offset ?? (Array.isArray(data.items) ? data.items.length : 0));
      } catch (cause) {
        if (!controller.signal.aborted) {
          setError(cause instanceof Error ? cause.message : 'Ocorreu um erro ao carregar os gastos.');
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    void loadExpenses();
    return () => controller.abort();
  }, []);

  async function loadMore() {
    if (loadingMore || !hasMore) return;
    setLoadingMore(true);
    setLoadMoreError('');
    try {
      const response = await fetch(`/api/expenses?limit=100&offset=${nextOffset}`);
      if (!response.ok) throw new Error('Não foi possível carregar os próximos gastos.');
      const data = await response.json() as ExpenseResponse;
      const page = Array.isArray(data.items) ? data.items : [];
      setItems((current) => [...current, ...page]);
      setHasMore(Boolean(data.has_more));
      setNextOffset(data.next_offset ?? nextOffset + page.length);
    } catch (cause) {
      setLoadMoreError(cause instanceof Error ? cause.message : 'Erro ao carregar os próximos gastos.');
    } finally {
      setLoadingMore(false);
    }
  }

  return (
    <main className="records-page">
      <header className="records-header">
        <div>
          <p className="records-eyebrow">CONTROLE RESIDENCIAL</p>
          <h1>Gastos</h1>
          <p className="records-subtitle">Consulte suas compras e os pagamentos associados.</p>
        </div>
        {!loading && !error && <span className="records-count">{items.length} {items.length === 1 ? 'gasto carregado' : 'gastos carregados'}</span>}
      </header>

      {loading && <div className="records-state" role="status"><span className="records-spinner" />Carregando gastos…</div>}
      {!loading && error && <div className="records-state records-error" role="alert">{error}</div>}
      {!loading && !error && items.length === 0 && (
        <div className="records-state records-empty"><span aria-hidden="true">◷</span><strong>Nenhum gasto encontrado</strong><p>As compras registradas aparecerão aqui.</p></div>
      )}

      {!loading && !error && items.length > 0 && (
        <>
        <section className="records-list" aria-label="Lista de gastos">
          {items.map((expense) => {
            const reconciled = isReconciled(expense);
            return (
              <article className="expense-card" key={expense.id}>
                <div className="expense-main">
                  <div className="expense-heading">
                    <div className="expense-merchant-wrap">
                      <h2 className="expense-merchant">{expense.merchant || 'Compra sem identificação'}</h2>
                      <time className="expense-date" dateTime={expense.purchase_date || undefined}>{expense.purchase_date ? new Date(`${expense.purchase_date}T00:00:00`).toLocaleDateString('pt-BR') : 'Data não identificada'}</time>
                      {expense.purchase_time && <span className="expense-date"> · {expense.purchase_time}</span>}
                      {expense.address && <div className="expense-date">{expense.address}</div>}
                      {expense.category && <div className="expense-date">{expense.category}</div>}
                    </div>
                    <span className={`reconciliation-badge ${reconciled ? 'is-reconciled' : 'is-pending'}`}>
                      <span aria-hidden="true">{reconciled ? '✓' : '○'}</span>{reconciled ? 'Conciliado' : 'Pendente'}
                    </span>
                  </div>
                  <div className="expense-total-label">Valor do gasto</div>
                  <div className="expense-total">{money(expense.amount, expense.currency)}</div>
                  {expense.receipt_key && openReceipt && <button type="button" className="receipt-link" onClick={() => openReceipt(expense.receipt_key!)}>Ver produtos da nota</button>}
                  {expense.payments.length > 0 && (
                    <div className="payment-list" aria-label={`Pagamentos de ${expense.merchant}`}>
                      <span className="payment-list-title">Pagamentos associados</span>
                      {expense.payments.map((payment, index) => (
                        <div className="payment-row" key={`${payment.method}-${index}`}>
                          <span className="payment-method">{payment.method || payment.raw_label || 'Pagamento'}</span>
                          <span className="payment-amount">{payment.amount == null ? 'Valor não identificado' : money(payment.amount, expense.currency)}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
                {expense.document && <div className="expense-document">
                  <span>Documento: {expense.document.document_type} · {expense.document.status}</span>
                  {expense.document.discount_amount != null && <span className={`discount-validation ${expense.document.discount_validation === false ? 'is-invalid' : expense.document.discount_validation == null ? 'is-pending' : ''}`}>
                    Subtotal {expense.document.gross_amount == null ? 'não identificado' : money(expense.document.gross_amount, expense.currency)} · desconto {money(expense.document.discount_amount, expense.currency)} · {expense.document.discount_validation === true ? 'desconto validado' : expense.document.discount_validation === false ? 'divergência no desconto' : 'desconto pendente de conferência'}
                  </span>}
                </div>}
              </article>
            );
          })}
        </section>
        {hasMore && <div className="records-load-more"><button type="button" onClick={loadMore} disabled={loadingMore}>{loadingMore ? 'Carregando…' : 'Carregar mais gastos'}</button>{loadMoreError && <p role="alert">{loadMoreError}</p>}</div>}
        </>
      )}
    </main>
  );
}
