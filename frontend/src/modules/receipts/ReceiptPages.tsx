import { useEffect, useState, type FormEvent } from 'react';
import './ReceiptPages.css';

type Product = { code: string; name: string; category?: string; quantity: string; unit: string; unit_price: string; discount: string; net?: string; track: boolean };
type Fiscal = { company: string | null; cnpj: string | null; address: string | null; date: string | null;
  time: string | null; number?: string | null; series?: string | null; total: string | null;
  adjustment?: string; products: Product[]; items_validated: boolean; reviewed?: boolean };
type Summary = { key: string; upload_id: string; company: string; date: string; total: string; has_items: boolean };
type Detail = { key: string; upload_id: string; receipt: Fiscal | null; stocked_indexes: number[]; total: string };
type PriceGroup = { id: string; name: string; unit: string; code: string; category: string; offers: { company: string; date: string; quantity: string; unit_price: string; receipt_key: string }[] };
type StockItem = { id: string; name: string; unit: string; quantity: number; movements: { id: string; type: string; date: string; quantity_milli: number; reason: string }[] };
const money = (v: string | number | null | undefined) => Number(v ?? 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const dateLabel = (s: string | null | undefined) => s ? s.split('-').reverse().join('/') : 'Não informada';
async function api<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: unknown };
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Não foi possível concluir a operação.');
  }
  return response.json() as Promise<T>;
}
const json = (method: string, body: unknown): RequestInit => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
const emptyProduct = (): Product => ({ code: '', name: '', quantity: '1', unit: 'UN', unit_price: '0', discount: '0', track: true });
const net = (p: Product) => Math.round(Number(p.quantity) * Number(p.unit_price) * 100) / 100 - Number(p.discount);

export function ReceiptsPage({ initialKey = '' }: { initialKey?: string }) {
  const [rows, setRows] = useState<Summary[]>([]);
  const [selected, setSelected] = useState(initialKey);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [draft, setDraft] = useState<Fiscal | null>(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [offset, setOffset] = useState(0);
  const [more, setMore] = useState(false);
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let live = true;
    api<{ items: Summary[]; has_more: boolean }>(`/api/receipts?limit=50&offset=${offset}`)
      .then(r => { if (live) { setRows(old => offset ? [...old, ...r.items] : r.items); setMore(r.has_more); } })
      .catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [offset, revision]);
  useEffect(() => {
    let live = true;
    setDetail(null); setDraft(null);
    if (selected) api<Detail>(`/api/receipts/${selected}`)
      .then(r => { if (live) setDetail(r); }).catch(e => { if (live) setError(e.message); });
    return () => { live = false; };
  }, [selected, revision]);
  async function reprocess() {
    if (!detail) return;
    setBusy(true); setError('');
    try { await api(`/api/processing/${detail.upload_id}`, { method: 'POST' }); setRevision(n => n + 1); setMessage('Nota analisada. Confira os dados.'); }
    catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function save(e: FormEvent) {
    e.preventDefault(); if (!draft || !detail) return;
    setBusy(true); setError('');
    try { await api(`/api/receipts/${detail.key}`, json('PUT', { ...draft, cnpj: draft.cnpj || '', address: draft.address || '', time: draft.time || '' }));
      setDraft(null); setOffset(0); setMessage('Nota revisada e gasto atualizado.'); setRevision(n => n + 1);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  async function stock() {
    if (!detail) return;
    setBusy(true); setError('');
    try { const r = await api<{ added: number }>(`/api/receipts/${detail.key}/stock`, { method: 'POST' });
      setOffset(0); setMessage(`${r.added} entradas registradas no estoque.`); setRevision(n => n + 1);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  function field(key: keyof Fiscal, value: string) { setDraft(d => d ? { ...d, [key]: value } : d); }
  function product(index: number, patch: Partial<Product>) {
    setDraft(d => d ? { ...d, products: d.products.map((p, i) => i === index ? { ...p, ...patch } : p) } : d);
  }
  function edit() {
    const f = detail?.receipt;
    if (!f) return;
    setDraft({ ...f, company: f.company || '', date: f.date || '', total: f.total || detail?.total || '',
      adjustment: f.adjustment || '0', products: f.products.map(p => ({ ...p, code: p.code || '', unit_price: p.unit_price || '0', discount: p.discount || '0' })) });
  }
  return <main className="receipt-page">
    <header><p className="receipt-eyebrow">COMPRAS DA CASA</p><h1>Notas <em>fiscais.</em></h1>
      <p>Dados da compra e produtos vinculados a um único gasto.</p></header>
    {error && <p className="receipt-error" role="alert">{error}</p>}
    {message && <p className="receipt-message" role="status">{message}</p>}
    <div className="receipt-columns">
      <section className="receipt-panel"><h2>Notas registradas</h2>
        {rows.length === 0 && <p>Envie uma nota fiscal para começar.</p>}
        {rows.map(r => <button className={selected === r.key ? 'receipt-choice selected' : 'receipt-choice'} key={r.key}
          onClick={() => { setSelected(r.key); setError(''); setMessage(''); }}>
          <strong>{r.company || 'Empresa não identificada'}</strong><span>{dateLabel(r.date)} · {money(r.total)}</span></button>)}
        {more && <button onClick={() => setOffset(n => n + 50)}>Carregar mais</button>}
      </section>
      <section className="receipt-panel">
        {!selected && <p>Selecione uma nota para ver seus detalhes.</p>}
        {selected && !detail && <p>Carregando nota…</p>}
        {detail && !detail.receipt && !draft && <><h2>Nota sem itens extraídos</h2><div className="receipt-actions">
          <button disabled={busy} onClick={reprocess}>Extrair dados da nota</button>
          <button onClick={() => setDraft({ company: rows.find(r => r.key === detail.key)?.company || '', date: rows.find(r => r.key === detail.key)?.date || '',
            total: detail.total || '', cnpj: '', address: '', time: '', adjustment: '0', products: [emptyProduct()], items_validated: false })}>Preencher itens</button>
        </div></>}
        {detail?.receipt && !draft && <>
          <div className="receipt-heading"><h2>{detail.receipt.company || 'Empresa não identificada'}</h2><span className="receipt-badge">Mercado</span></div>
          <dl className="receipt-meta">
            <div><dt>Data e hora</dt><dd>{dateLabel(detail.receipt.date)} · {detail.receipt.time || 'Hora não informada'}</dd></div>
            <div><dt>Local</dt><dd>{detail.receipt.address || 'Não informado'}</dd></div>
            <div><dt>CNPJ</dt><dd>{detail.receipt.cnpj || 'Não informado'}</dd></div>
            <div><dt>Nota / série</dt><dd>{detail.receipt.number || '—'} / {detail.receipt.series || '—'}</dd></div>
          </dl>
          <div className="receipt-total"><span>Total do gasto</span><strong>{money(detail.total)}</strong></div>
          <h2>Produtos da nota</h2>
          {!detail.receipt.items_validated && <p className="receipt-error">Confira os itens e a soma antes de adicionar ao estoque.</p>}
          <div className="receipt-table-wrap"><table><thead><tr><th>Produto</th><th>Qtd.</th><th>Unitário</th><th>Desconto</th><th>Líquido</th></tr></thead>
            <tbody>{detail.receipt.products.map((p, i) => <tr key={i}><td><strong>{p.name}</strong><small>{p.code || 'Sem código'} {detail.stocked_indexes.includes(i) ? '· Em estoque' : ''}</small></td>
              <td>{p.quantity} {p.unit}</td><td>{money(p.unit_price)}</td><td>{money(p.discount)}</td><td>{money(p.net ?? net(p))}</td></tr>)}</tbody></table></div>
          <div className="receipt-actions">
            {!detail.stocked_indexes.length && <button disabled={busy} onClick={edit}>Revisar dados e itens</button>}
            {detail.receipt.reviewed && <button disabled={busy} onClick={stock}>Adicionar itens ao estoque</button>}
            {!detail.receipt.reviewed && <span>Revise e salve para liberar a entrada no estoque.</span>}
          </div>
        </>}
        {draft && <form onSubmit={save} className="receipt-form">
          <h2>Revisar nota</h2>
          <div className="receipt-fields">
            {([['company','Empresa','text'],['cnpj','CNPJ','text'],['address','Local','text'],['number','Número','text'],['series','Série','text'],['date','Data','date'],['time','Hora','time'],['total','Total da nota','number'],['adjustment','Ajuste adicional','number']] as const).map(([k,label,type]) =>
              <label key={k}>{label}<input type={type} step={type === 'number' ? '0.01' : type === 'time' ? '1' : undefined}
                required={k === 'company' || k === 'date' || k === 'total'} value={draft[k] ?? ''} onChange={e => field(k,e.target.value)} /></label>)}
          </div>
          {draft.products.map((p,i) => <fieldset key={i}><legend>Item {i+1}</legend><div className="receipt-fields">
            {([['name','Produto','text'],['code','Código','text'],['category','Categoria (opcional)','text'],['quantity','Quantidade','number'],['unit_price','Preço unitário','number'],['discount','Desconto','number']] as const).map(([k,label,type]) =>
              <label key={k}>{label}<input required={k !== 'code' && k !== 'category'} type={type} min={type === 'number' ? (k === 'quantity' ? '0.001' : '0') : undefined}
                step={type === 'number' ? (k === 'quantity' ? '0.001' : '0.01') : undefined} value={p[k] ?? ''} onChange={e => product(i,{[k]:e.target.value})} /></label>)}
            <label>Unidade<select value={p.unit} onChange={e => product(i,{unit:e.target.value})}>{['UN','KG','L','LT','PC','CX'].map(u => <option key={u}>{u}</option>)}</select></label>
            <label className="receipt-check"><input type="checkbox" checked={p.track} onChange={e => product(i,{track:e.target.checked})} /> Incluir no estoque</label>
          </div><p>Líquido {money(net(p))}</p><button type="button" onClick={() => setDraft({ ...draft, products: draft.products.filter((_,j) => i !== j) })}>Remover item</button></fieldset>)}
          <p>Soma dos itens e ajuste {money(draft.products.reduce((a,p) => a + net(p), Number(draft.adjustment || 0)))}</p>
          <div className="receipt-actions"><button type="button" onClick={() => setDraft(null)}>Cancelar</button>
            <button type="button" onClick={() => setDraft({ ...draft, products: [...draft.products,emptyProduct()] })}>Adicionar item</button>
            <button disabled={busy} type="submit">Salvar revisão</button></div>
        </form>}
      </section>
    </div>
  </main>;
}

export function PricesPage({ openReceipt }: { openReceipt: (key: string) => void }) {
  const [groups, setGroups] = useState<PriceGroup[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [selected, setSelected] = useState('');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [offset, setOffset] = useState(0);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const limit = 30;
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError('');
    const timer = window.setTimeout(() => {
      const params = new URLSearchParams({ q: query.trim(), category, offset: String(offset), limit: String(limit) });
      api<{ items: PriceGroup[]; categories: string[]; total: number }>(`/api/product-prices?${params}`, { signal: controller.signal })
        .then(r => {
          if (controller.signal.aborted) return;
          setGroups(r.items); setCategories(r.categories); setTotal(r.total);
          setSelected(old => r.items.some(g => g.id === old) ? old : (r.items[0]?.id || ''));
        })
        .catch(e => { if (!controller.signal.aborted) { setError(e.message); setGroups([]); setTotal(0); setSelected(''); } })
        .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    }, query ? 250 : 0);
    return () => { window.clearTimeout(timer); controller.abort(); };
  }, [query, category, offset, attempt]);
  const p = groups.find(x => x.id === selected);
  const offers = p?.offers.slice().sort((a,b) => Number(a.unit_price)-Number(b.unit_price)) || [];
  return <main className="receipt-page"><header><p className="receipt-eyebrow">COMPARAÇÃO</p><h1>Preços por <em>produto.</em></h1>
    <p>Busque produtos e compare preços líquidos por unidade ou kg nas notas revisadas.</p></header>
    <section className="receipt-panel price-filters" aria-label="Filtros de produtos">
      <label>Buscar produto ou categoria<input type="search" placeholder="Ex. arroz, hortifruti ou código" value={query}
        onChange={e => { setQuery(e.target.value); setOffset(0); }} /></label>
      <label>Categoria<select value={category} onChange={e => { setCategory(e.target.value); setOffset(0); }}>
        <option value="">Todas as categorias</option>{categories.map(c => <option key={c}>{c}</option>)}
      </select></label>
    </section>
    {error && <p className="receipt-error" role="alert">{error} <button onClick={() => setAttempt(n => n+1)}>Tentar novamente</button></p>}
    {loading && <p role="status">Carregando produtos…</p>}
    {!loading && !error && <div className="price-layout">
      <section className="receipt-panel"><h2>Produtos</h2><p className="price-count">
        {total ? `${offset+1}–${Math.min(offset+limit,total)} de ${total}` : 'Nenhum resultado'}
      </p>
        {groups.length === 0 ? <p>{query || category ? 'Nenhum produto corresponde à busca.' : 'Revise uma nota fiscal para começar.'}</p> :
          <ul className="price-list">{groups.map(g => <li key={g.id}><button type="button" aria-pressed={selected === g.id}
            onClick={() => setSelected(g.id)}><strong>{g.name}</strong><span>{g.category} · {g.unit}</span></button></li>)}</ul>}
        {total > limit && <div className="receipt-actions"><button disabled={offset === 0} onClick={() => setOffset(Math.max(0,offset-limit))}>Anterior</button>
          <button disabled={offset+limit >= total} onClick={() => setOffset(offset+limit)}>Próxima</button></div>}
      </section>
      <section className="receipt-panel"><h2>Histórico de preços</h2>
        {!p ? <p>Selecione um produto para ver as ofertas.</p> : <>
          <p><strong>{p.name}</strong> · {p.category}</p>
          <div className="receipt-table-wrap"><table><thead><tr><th>Mercado</th><th>Data</th><th>Preço / {p.unit}</th><th>Nota</th></tr></thead>
            <tbody>{offers.map((o,i) => <tr key={i}><td>{o.company} {Number(o.unit_price) === Number(offers[0].unit_price) && <span className="receipt-badge">Menor observado</span>}</td>
              <td>{dateLabel(o.date)}</td><td>{money(o.unit_price)}</td><td><button onClick={() => openReceipt(o.receipt_key)}>Ver nota</button></td></tr>)}</tbody></table></div>
        </>}
      </section>
    </div>}
  </main>;
}

export function StockPage() {
  const [items,setItems] = useState<StockItem[]>([]);
  const [selected,setSelected] = useState('');
  const [quantity,setQuantity] = useState('');
  const [reason,setReason] = useState('Consumo');
  const [day,setDay] = useState(new Date().toLocaleDateString('sv-SE'));
  const [error,setError] = useState('');
  const [message,setMessage] = useState('');
  const [revision,setRevision] = useState(0);
  const [busy,setBusy] = useState(false);
  useEffect(() => { api<{items: StockItem[]}>('/api/inventory').then(r => setItems(r.items)).catch(e => setError(e.message)); }, [revision]);
  async function withdraw(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError('');
    try { await api('/api/inventory/withdrawals', json('POST', { product_id: selected, quantity, date: day, reason, request_id: globalThis.crypto?.randomUUID?.() || `web-${Date.now()}-${Math.random()}` }));
      setSelected(''); setQuantity(''); setMessage('Baixa registrada.'); setRevision(n => n+1);
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }
  const p = items.find(x => x.id === selected);
  return <main className="receipt-page"><header><p className="receipt-eyebrow">DESPENSA</p><h1>Estoque da <em>casa.</em></h1>
    <p>Acompanhe as entradas e dê baixa no consumo ou em perdas.</p></header>
    {error && <p className="receipt-error" role="alert">{error}</p>}{message && <p className="receipt-message" role="status">{message}</p>}
    <section className="receipt-panel"><h2>Saldo por produto</h2>
      {items.length === 0 && <p>Revise uma nota e adicione seus itens ao estoque.</p>}
      <div className="receipt-table-wrap"><table><thead><tr><th>Produto</th><th>Saldo</th><th>Ação</th></tr></thead><tbody>
        {items.map(x => <tr key={x.id}><td>{x.name}</td><td>{x.quantity.toLocaleString('pt-BR')} {x.unit}</td>
          <td><button disabled={x.quantity <= 0} onClick={() => setSelected(x.id)}>Dar baixa</button></td></tr>)}</tbody></table></div>
      {p && <form className="receipt-form" onSubmit={withdraw}><h3>Baixa de {p.name}</h3><div className="receipt-fields">
        <label>Quantidade ({p.unit})<input type="number" min="0.001" max={p.quantity} step="0.001" required value={quantity} onChange={e => setQuantity(e.target.value)} /></label>
        <label>Data<input type="date" required value={day} onChange={e => setDay(e.target.value)} /></label>
        <label>Motivo<select value={reason} onChange={e => setReason(e.target.value)}><option>Consumo</option><option>Perda</option><option>Doação</option><option>Outro</option></select></label>
      </div><div className="receipt-actions"><button type="button" onClick={() => setSelected('')}>Cancelar</button><button disabled={busy}>Confirmar baixa</button></div></form>}
    </section>
    <section className="receipt-panel"><h2>Movimentações recentes</h2><div className="receipt-table-wrap"><table><thead><tr><th>Produto</th><th>Data</th><th>Tipo</th><th>Quantidade</th><th>Motivo</th></tr></thead>
      <tbody>{items.flatMap(x => x.movements.map(m => ({ ...m, name:x.name, unit:x.unit }))).sort((a,b) => b.date.localeCompare(a.date)).slice(0,100).map(m =>
        <tr key={m.id}><td>{m.name}</td><td>{dateLabel(m.date)}</td><td>{m.type}</td><td>{(m.quantity_milli/1000).toLocaleString('pt-BR')} {m.unit}</td><td>{m.reason}</td></tr>)}</tbody></table></div></section>
  </main>;
}
