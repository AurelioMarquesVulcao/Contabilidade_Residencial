import { useEffect, useState } from 'react';
import { ArrowRight, BarChart3, CalendarDays, Package, ReceiptText, Store, Upload, Wallet } from 'lucide-react';
import './Dashboard.css';

type Summary = { total: number; count: number; average: number; currency: string; by_merchant: { merchant: string; total: number; count: number }[] };
type Receipt = { key: string; company: string; date: string; total: string | number; has_items: boolean };
type Props = { navigate: (page: 'upload' | 'insights' | 'receipts' | 'prices' | 'stock') => void; openReceipt: (key: string) => void };
const brl = (value: number | string) => new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(Number(value) || 0);
function monthNow() { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; }
function dateLabel(value: string) { const [y, m, d] = (value || '').split('-'); return d ? `${d}/${m}/${y}` : 'Data não informada'; }
export default function Dashboard({ navigate, openReceipt }: Props) {
  const [month, setMonth] = useState(monthNow);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [receipts, setReceipts] = useState<Receipt[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError('');
    Promise.all([
      fetch(`/api/insights?month=${month}`, { signal: controller.signal }),
      fetch('/api/receipts?limit=5', { signal: controller.signal })
    ]).then(async ([a, b]) => {
      if (!a.ok || !b.ok) throw new Error('Não foi possível conectar aos dados financeiros.');
      const [s, r] = await Promise.all([a.json(), b.json()]);
      setSummary(s); setReceipts(r.items || []);
    }).catch((e: unknown) => {
      if (!controller.signal.aborted) { setSummary(null); setReceipts([]); setError(e instanceof Error ? e.message : 'Falha na conexão.'); }
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [month, attempt]);
  const merchants = [...(summary?.by_merchant || [])].sort((a,b) => b.total - a.total).slice(0, 5);
  const max = Math.max(0, ...merchants.map(m => m.total));
  return <main className="dashboard">
    <header className="dash-heading"><div><div className="dash-kicker"><span /> CASA.CONTA / VISÃO GERAL</div><h1>Finanças da casa</h1><p>Gastos, notas fiscais e estoque em um só lugar.</p></div>
      <button className="dash-primary" onClick={() => navigate('upload')}><Upload size={17} /> Enviar comprovante</button></header>
    <div className="dash-toolbar"><h2>Resumo financeiro</h2><label className="dash-month"><CalendarDays size={16} /><input type="month" aria-label="Mês do resumo" value={month} onChange={e => { if (e.target.value) setMonth(e.target.value); }} /></label></div>
    {error && <div className="dash-error" role="alert">{error} <button onClick={() => setAttempt(a => a + 1)}>Tentar novamente</button></div>}
    {loading && <p role="status" className="dash-muted">Carregando resumo…</p>}
    {!loading && !error && summary && <>
      <section className="dash-metrics" aria-label="Indicadores do mês">
        <article className="dash-metric dash-featured"><span className="dash-icon"><Wallet size={20} /></span><span>Total de gastos</span><strong>{brl(summary.total)}</strong><small>No mês selecionado</small></article>
        <article className="dash-metric"><span className="dash-icon"><ReceiptText size={20} /></span><span>Lançamentos</span><strong>{summary.count}</strong><small>Despesas registradas</small></article>
        <article className="dash-metric"><span className="dash-icon"><BarChart3 size={20} /></span><span>Média por gasto</span><strong>{brl(summary.average)}</strong><small>Por lançamento</small></article>
      </section>
      <section className="dash-panels">
        <article className="dash-panel"><div className="dash-panel-head"><div><h2>Notas fiscais recentes</h2><p>Últimos comprovantes processados</p></div><ReceiptText size={20} /></div>
          {receipts.length ? <ul className="dash-receipts">{receipts.map(r => <li key={r.key}><button onClick={() => openReceipt(r.key)}><span className="dash-receipt-icon"><Store size={17} /></span><span><b>{r.company || 'Empresa não identificada'}</b><small>{dateLabel(r.date)}</small></span><strong>{brl(r.total)}</strong><ArrowRight size={15} /></button></li>)}</ul> : <p className="dash-empty">Nenhuma nota processada ainda. Envie um comprovante para começar.</p>}
          <button className="dash-link" onClick={() => navigate('receipts')}>Ver todas as notas <ArrowRight size={15} /></button>
        </article>
        <article className="dash-panel"><div className="dash-panel-head"><div><h2>Gastos por mercado</h2><p>Principais empresas no mês</p></div><Store size={20} /></div>
          {merchants.length ? <ul className="dash-bars">{merchants.map(m => <li key={m.merchant}><div><span>{m.merchant}</span><b>{brl(m.total)}</b></div><i><span style={{width: `${max ? Math.max(0,m.total/max)*100 : 0}%`}} /></i></li>)}</ul> : <p className="dash-empty">Os mercados aparecerão quando houver gastos neste mês.</p>}
          <button className="dash-link" onClick={() => navigate('insights')}>Abrir insights <ArrowRight size={15} /></button>
        </article>
      </section>
    </>}
    <section className="dash-shortcuts" aria-label="Acesso rápido"><button onClick={() => navigate('prices')}><Store size={19} /><span>Comparar preços</span><ArrowRight size={16} /></button><button onClick={() => navigate('stock')}><Package size={19} /><span>Estoque da casa</span><ArrowRight size={16} /></button></section>
  </main>;
}
