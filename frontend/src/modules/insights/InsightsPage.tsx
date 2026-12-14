import { useEffect, useState } from 'react';
import { BarChart3, CalendarDays, CircleHelp, ReceiptText, RefreshCw, Store, WalletCards } from 'lucide-react';
import './InsightsPage.css';

type Merchant = { merchant: string; total: number; count: number };
type Insights = { currency: string; month: string; total: number; count: number; average: number; by_merchant: Merchant[]; reconciliation: { matched: number; unmatched: number; unknown: number } };
function currentMonth() { const now = new Date(); return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`; }
function money(value: number, currency: string) { try { return new Intl.NumberFormat('pt-BR', { style: 'currency', currency }).format(value); } catch { return `${currency} ${new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2 }).format(value)}`; } }

export default function InsightsPage() {
  const [month, setMonth] = useState(currentMonth);
  const [retryCount, setRetryCount] = useState(0);
  const [data, setData] = useState<Insights | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController(); setLoading(true); setError(''); setData(null);
    fetch(`/api/insights?month=${encodeURIComponent(month)}`, { signal: controller.signal })
      .then(async (response) => { if (!response.ok) throw new Error('Não foi possível carregar os insights. Tente novamente.'); return response.json() as Promise<Insights>; })
      .then(setData)
      .catch((reason: unknown) => { if (reason instanceof Error && reason.name === 'AbortError') return; setError(reason instanceof Error ? reason.message : 'Ocorreu um erro ao carregar os insights.'); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [month, retryCount]);
  const currency = data?.currency || 'BRL';
  const merchants = [...(data?.by_merchant ?? [])].sort((a, b) => b.total - a.total).slice(0, 5);
  const merchantMax = Math.max(0, ...merchants.map((item) => item.total));
  return <main className="insights-page">
    <header className="insights-heading"><div><span className="insights-eyebrow"><span /> VISÃO DO SEU MÊS</span><h1>Seus <em>insights.</em></h1><p>Acompanhe seus gastos e veja para onde vai o orçamento da casa.</p></div><label className="insights-month"><CalendarDays size={17} aria-hidden="true" /><span>Mês</span><input type="month" aria-label="Selecionar mês" value={month} onChange={(event) => setMonth(event.target.value)} /></label></header>
    {loading && <div className="insights-message" role="status"><span className="insights-spinner" />Carregando insights…</div>}
    {!loading && error && <div className="insights-message insights-error" role="alert"><CircleHelp size={20} /><div><strong>Não foi possível carregar</strong><span>{error}</span><button type="button" onClick={() => setRetryCount((value) => value + 1)}>Tentar novamente <RefreshCw size={14} /></button></div></div>}
    {!loading && !error && data && data.count === 0 && <div className="insights-message insights-empty" role="status"><ReceiptText size={22} /><div><strong>Nenhum gasto neste mês</strong><span>Quando houver despesas registradas, o resumo aparecerá aqui.</span></div></div>}
    {!loading && !error && data && data.count > 0 && <>
      <section className="insights-metrics" aria-label="Resumo de gastos"><article className="insights-card insights-total"><span className="insights-card-icon"><WalletCards size={19} /></span><span className="insights-card-label">Total de gastos</span><strong>{money(data.total, currency)}</strong><small>Despesas no mês</small></article><article className="insights-card"><span className="insights-card-icon"><ReceiptText size={19} /></span><span className="insights-card-label">Lançamentos</span><strong>{data.count}</strong><small>{data.count === 1 ? 'despesa registrada' : 'despesas registradas'}</small></article><article className="insights-card"><span className="insights-card-icon"><BarChart3 size={19} /></span><span className="insights-card-label">Média por gasto</span><strong>{money(data.average, currency)}</strong><small>Por despesa registrada</small></article></section>
      <section className="insights-lower"><article className="insights-panel"><div className="insights-panel-title"><span className="insights-panel-icon"><Store size={18} /></span><div><h2>Principais comerciantes</h2><p>Onde você mais gastou neste mês</p></div></div>{merchants.length === 0 ? <p className="insights-subempty">Sem comerciantes para exibir.</p> : <ol className="merchant-list">{merchants.map((item, index) => <li key={`${item.merchant}-${index}`}><div className="merchant-topline"><span className="merchant-name"><i>{String(index + 1).padStart(2, '0')}</i>{item.merchant}</span><strong>{money(item.total, currency)}</strong></div><div className="merchant-track"><span style={{ width: `${merchantMax > 0 ? (item.total / merchantMax) * 100 : 0}%` }} /></div><small>{item.count} {item.count === 1 ? 'despesa' : 'despesas'}</small></li>)}</ol>}</article>
        <article className="insights-panel reconciliation-panel"><div className="insights-panel-title"><span className="insights-panel-icon"><ReceiptText size={18} /></span><div><h2>Reconciliação</h2><p>Situação das despesas do mês</p></div></div><ul className="reconciliation-list"><li><span><i className="reconciliation-dot matched" />Conciliadas</span><strong>{data.reconciliation.matched}</strong></li><li><span><i className="reconciliation-dot unmatched" />Não conciliadas</span><strong>{data.reconciliation.unmatched}</strong></li><li><span><i className="reconciliation-dot unknown" />Sem informação</span><strong>{data.reconciliation.unknown}</strong></li></ul><p className="reconciliation-note">Valores baseados nas despesas registradas.</p></article></section><footer className="insights-footer">Resumo de despesas · {data.month}</footer>
    </>}
  </main>;
}
