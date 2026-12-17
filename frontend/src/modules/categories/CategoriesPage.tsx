import { useEffect, useRef, useState } from 'react';
import { CalendarDays, ChartNoAxesCombined, CircleHelp, Expand, RefreshCw, X } from 'lucide-react';
import './CategoriesPage.css';

type Merchant = { merchant: string; total: number; count: number };
type Transaction = { merchant: string; amount: number; purchase_date: string | null };
type Category = { category: string; total: number; count: number; share: number; merchants: Merchant[]; transactions: Transaction[] };
type Summary = { currency: string; month: string; total: number; count: number; categories: Category[] };

function currentMonth() { const now = new Date(); return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`; }
function money(value: number, currency: string) { try { return new Intl.NumberFormat('pt-BR', { style: 'currency', currency }).format(value); } catch { return `R$ ${value.toFixed(2)}`; } }
const icons: Record<string, string> = { Transporte: '↗', Joias: '◇', Streaming: '▷', 'Vestuário e acessórios': '◉', 'Beleza e cuidados pessoais': '✳', Alimentação: '♨', Mercado: '▤', 'Saúde e farmácia': '+', Pets: '♡', 'Casa e contas': '⌂', 'Compras e serviços': '□', Outros: '…' };

export default function CategoriesPage() {
  const [month, setMonth] = useState(currentMonth);
  const [retryCount, setRetryCount] = useState(0);
  const [data, setData] = useState<Summary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expandedCategory, setExpandedCategory] = useState<Category | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError(''); setData(null);
    fetch(`/api/expense-categories?month=${encodeURIComponent(month)}`, { signal: controller.signal })
      .then(async (response) => { if (!response.ok) throw new Error('Não foi possível carregar as categorias. Tente novamente.'); return response.json() as Promise<Summary>; })
      .then(setData)
      .catch((reason: unknown) => { if (reason instanceof Error && reason.name === 'AbortError') return; setError(reason instanceof Error ? reason.message : 'Ocorreu um erro ao carregar as categorias.'); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [month, retryCount]);
  useEffect(() => {
    if (!expandedCategory) return;
    const previousFocus = document.activeElement;
    closeButtonRef.current?.focus();
    function onKeyDown(event: KeyboardEvent) { if (event.key === 'Escape') setExpandedCategory(null); }
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      if (previousFocus instanceof HTMLElement && previousFocus.isConnected) previousFocus.focus();
    };
  }, [expandedCategory]);
  const currency = data?.currency || 'BRL';
  return <main className="categories-page">
    <header className="categories-heading"><div><span className="categories-eyebrow"><span /> GASTOS ORGANIZADOS</span><h1>Por <em>categoria.</em></h1><p>Veja quanto foi para transporte, joias, alimentação, mercado e outros grupos.</p></div><label className="categories-month"><CalendarDays size={17} aria-hidden="true" /><span>Mês</span><input type="month" aria-label="Selecionar mês" value={month} onChange={(event) => setMonth(event.target.value)} /></label></header>
    {loading && <div className="categories-state" role="status"><span className="categories-spinner" />Carregando categorias…</div>}
    {!loading && error && <div className="categories-state categories-error" role="alert"><CircleHelp size={20} /><div><strong>Não foi possível carregar</strong><span>{error}</span><button type="button" onClick={() => setRetryCount((value) => value + 1)}>Tentar novamente <RefreshCw size={14} /></button></div></div>}
    {!loading && !error && data && data.count === 0 && <div className="categories-state categories-empty" role="status"><ChartNoAxesCombined size={22} /><div><strong>Nenhum gasto neste mês</strong><span>As categorias aparecem quando houver despesas registradas.</span></div></div>}
    {!loading && !error && data && data.count > 0 && <>
      <section className="categories-summary" aria-label="Resumo do mês"><div><span>Total categorizado</span><strong>{money(data.total, currency)}</strong></div><span>{data.count} {data.count === 1 ? 'lançamento' : 'lançamentos'} · {data.categories.length} {data.categories.length === 1 ? 'categoria' : 'categorias'}</span></section>
      <section className="category-grid" aria-label="Gastos agrupados por categoria">{data.categories.map((category) => <article className="category-card" key={category.category}>
        <header className="category-card-heading"><span className="category-icon" aria-hidden="true">{icons[category.category] || '•'}</span><div><h2>{category.category}</h2><span>{category.count} {category.count === 1 ? 'gasto' : 'gastos'}</span></div><strong>{money(category.total, currency)}</strong><button className="category-expand" type="button" aria-label={`Maximizar categoria ${category.category}`} onClick={() => setExpandedCategory(category)}><Expand size={16} /><span>Maximizar</span></button></header>
        <div className="category-bar" role="meter" aria-label={`${category.share}% do total`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={category.share}><span style={{ width: `${category.share}%` }} /></div>
        <div className="category-share">{category.share.toLocaleString('pt-BR')}% do total do mês</div>
        <ul className="category-merchants">{category.merchants.slice(0, 5).map((merchant) => <li key={merchant.merchant}><span title={merchant.merchant}>{merchant.merchant}</span><strong>{money(merchant.total, currency)}</strong></li>)}</ul>
        {category.merchants.length > 5 && <p className="category-more">e mais {category.merchants.length - 5} {category.merchants.length - 5 === 1 ? 'estabelecimento' : 'estabelecimentos'}</p>}
      </article>)}</section>
      <p className="categories-note">Categorias sugeridas automaticamente pelo nome do estabelecimento. “Outros” reúne descrições que ainda não se encaixam nas regras atuais.</p>
      {expandedCategory && <div className="category-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setExpandedCategory(null); }}>
        <section className="category-modal" role="dialog" aria-modal="true" aria-labelledby="category-modal-title">
          <header className="category-modal-header"><div><span className="categories-eyebrow"><span /> {month}</span><h2 id="category-modal-title">Gastos: {expandedCategory.category}</h2><p>{expandedCategory.count} {expandedCategory.count === 1 ? 'lançamento' : 'lançamentos'} · {money(expandedCategory.total, currency)}</p></div><button ref={closeButtonRef} className="category-modal-close" type="button" aria-label="Fechar visualização ampliada" onClick={() => setExpandedCategory(null)}><X size={19} /></button></header>
          <ul className="category-transactions">{expandedCategory.transactions.map((transaction, index) => <li key={`${transaction.purchase_date ?? 'sem-data'}-${transaction.merchant}-${index}`}><div><strong title={transaction.merchant}>{transaction.merchant}</strong><time dateTime={transaction.purchase_date ?? undefined}>{transaction.purchase_date ? new Date(`${transaction.purchase_date}T00:00:00`).toLocaleDateString('pt-BR') : 'Data não identificada'}</time></div><b>{money(transaction.amount, currency)}</b></li>)}</ul>
        </section>
      </div>}
    </>}
  </main>;
}
