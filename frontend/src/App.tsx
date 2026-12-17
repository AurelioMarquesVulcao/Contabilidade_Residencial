import { useEffect, useRef, useState, type ChangeEvent, type DragEvent } from 'react';
import { Check, CloudUpload, FileImage, FileText, LoaderCircle, ShieldCheck, UploadCloud, X } from 'lucide-react';
import Dashboard from './modules/dashboard/Dashboard';
import RecordsPage from './modules/records/RecordsPage';
import InsightsPage from './modules/insights/InsightsPage';
import CategoriesPage from './modules/categories/CategoriesPage';
import { ReceiptsPage, PricesPage, StockPage } from './modules/receipts/ReceiptPages';

type UploadStatus = 'queued' | 'uploading' | 'processing' | 'success' | 'error';
type UploadFile = { id: string; file: File; status: UploadStatus; progress: number; message?: string; processingMessage?: string };
const MAX_SIZE = 10 * 1024 * 1024;

function formatSize(bytes: number) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1).replace('.', ',')} MB`;
}
function accepted(file: File) {
  return ['application/pdf', 'image/jpeg', 'image/png', 'image/gif', 'image/webp', 'image/heic', 'image/heif'].includes(file.type)
    || /\.(heic|heif)$/i.test(file.name);
}

type Page = 'dashboard' | 'upload' | 'records' | 'insights' | 'categories' | 'receipts' | 'prices' | 'stock';
const routes: Record<Page, string> = { dashboard: 'inicio', upload: 'enviar', records: 'gastos', insights: 'insights', categories: 'categorias', receipts: 'notas', prices: 'precos', stock: 'estoque' };
function pageFromHash(): Page {
  const slug = window.location.hash.slice(1).split('/')[0].toLowerCase();
  return (Object.keys(routes) as Page[]).find(page => routes[page] === slug) || 'dashboard';
}

export default function App() {
  const [activePage, updatePage] = useState<Page>(pageFromHash);
  function setActivePage(page: Page) {
    updatePage(page);
    if (window.location.hash !== '#' + routes[page]) window.location.hash = routes[page];
  }
  useEffect(() => {
    const onHashChange = () => {
      updatePage(pageFromHash());
      setReceiptKey(window.location.hash.startsWith('#notas/') ? window.location.hash.slice(7) : '');
    };
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);
  const [receiptKey, setReceiptKey] = useState(() => window.location.hash.startsWith('#notas/') ? window.location.hash.slice(7) : '');
  function openReceipt(key: string) {
    setReceiptKey(key); updatePage('receipts'); window.location.hash = 'notas/' + key;
  }
  const inputRef = useRef<HTMLInputElement>(null);
  const [items, setItems] = useState<UploadFile[]>([]);
  const [dragging, setDragging] = useState(false);
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  function addFiles(files: FileList | File[]) {
    const incoming = Array.from(files);
    const valid = incoming.filter((file) => accepted(file) && file.size <= MAX_SIZE);
    const rejected = incoming.length - valid.length;
    setItems((current) => {
      const known = new Set(current.map((item) => `${item.file.name}:${item.file.size}:${item.file.lastModified}`));
      const fresh = valid.filter((file) => !known.has(`${file.name}:${file.size}:${file.lastModified}`));
      if (fresh.length === 0 && rejected === 0) setNotice('Esses arquivos já estão na lista.');
      else setNotice(rejected ? `${rejected} arquivo(s) ignorado(s). Use JPG, PNG, GIF, WebP ou PDF de até 10 MB.` : '');
      return [...current, ...fresh.map((file) => ({ id: `${file.name}-${file.lastModified}-${Math.random()}`, file, status: 'queued' as const, progress: 0 }))];
    });
  }
  function onInput(event: ChangeEvent<HTMLInputElement>) {
    if (event.target.files) addFiles(event.target.files);
    event.target.value = '';
  }
  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault(); setDragging(false);
    if (event.dataTransfer.files) addFiles(event.dataTransfer.files);
  }
  function remove(id: string) { setItems((current) => current.filter((item) => item.id !== id)); }

  async function upload() {
    const queued = items.filter((item) => item.status === 'queued' || item.status === 'error');
    if (!queued.length || busy) return;
    setBusy(true); setNotice('');
    for (const item of queued) {
      setItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, status: 'uploading', progress: 15, message: undefined } : entry));
      try {
        const body = new FormData();
        const file = /\.(heic|heif)$/i.test(item.file.name) && !['image/heic','image/heif'].includes(item.file.type)
          ? new File([item.file], item.file.name, { type: 'image/heic' }) : item.file;
        body.append('files', file, file.name);
        const response = await fetch('/api/uploads', { method: 'POST', body });
        if (!response.ok) {
          let detail = `Falha no envio (${response.status}).`;
          try { const result = await response.json(); if (typeof result.detail === 'string') detail = result.detail; else if (typeof result.message === 'string') detail = result.message; } catch { /* resposta sem JSON */ }
          throw new Error(detail);
        }
        const uploaded = await response.json() as { files?: Array<{ id?: string }> };
        const uploadId = uploaded.files?.[0]?.id;
        if (!uploadId) {
          setItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, status: 'success', progress: 100, processingMessage: 'Arquivo salvo; não foi possível iniciar a análise.' } : entry));
          continue;
        }
        setItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, status: 'processing', progress: 60 } : entry));
        try {
          const processed = await fetch(`/api/processing/${encodeURIComponent(uploadId)}`, { method: 'POST' });
          if (!processed.ok) throw new Error(`Falha na análise (${processed.status}).`);
          const result = await processed.json() as { status?: string; warnings?: string[] };
          const processingMessage = result.status === 'pending'
            ? 'Arquivo salvo; PDF aguardando suporte de leitura.'
            : result.warnings?.length
              ? 'OCR concluído; confira os dados reconhecidos.'
              : 'Arquivo enviado e analisado.';
          setItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, status: 'success', progress: 100, processingMessage } : entry));
        } catch {
          setItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, status: 'success', progress: 100, processingMessage: 'Arquivo salvo; análise automática indisponível.' } : entry));
        }
      } catch (error) {
        setItems((current) => current.map((entry) => entry.id === item.id ? { ...entry, status: 'error', progress: 0, message: error instanceof Error ? error.message : 'Não foi possível enviar.' } : entry));
      }
    }
    setBusy(false);
  }

  const pending = items.some((item) => item.status === 'queued' || item.status === 'error');
  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="#inicio" aria-label="Contabilidade Residencial, início"><span className="brand-mark"><span /><span /><span /><span /></span><span>casa<span className="brand-dot">.</span>conta</span></a>
        <nav className="main-nav" aria-label="Navegação principal">
          <button type="button" aria-current={activePage === 'dashboard' ? 'page' : undefined} onClick={() => setActivePage('dashboard')}>Início</button>
          <button type="button" aria-current={activePage === 'upload' ? 'page' : undefined} onClick={() => setActivePage('upload')}>Enviar</button>
          <button type="button" aria-current={activePage === 'records' ? 'page' : undefined} onClick={() => setActivePage('records')}>Gastos</button>
          <button type="button" aria-current={activePage === 'insights' ? 'page' : undefined} onClick={() => setActivePage('insights')}>Insights</button>
          <button type="button" aria-current={activePage === 'categories' ? 'page' : undefined} onClick={() => setActivePage('categories')}>Categorias</button>
          <button type="button" aria-current={activePage === 'receipts' ? 'page' : undefined} onClick={() => { setReceiptKey(''); setActivePage('receipts'); }}>Notas fiscais</button>
          <button type="button" aria-current={activePage === 'prices' ? 'page' : undefined} onClick={() => setActivePage('prices')}>Preços</button>
          <button type="button" aria-current={activePage === 'stock' ? 'page' : undefined} onClick={() => setActivePage('stock')}>Estoque</button>
        </nav>
        <div className="private-label"><ShieldCheck size={16} strokeWidth={1.8} /><span>Área privada</span></div>
      </header>
      {activePage === 'dashboard' && <Dashboard navigate={setActivePage} openReceipt={openReceipt} />}
      {activePage === 'records' && <RecordsPage openReceipt={openReceipt} />}
      {activePage === 'receipts' && <ReceiptsPage key={receiptKey} initialKey={receiptKey} />}
      {activePage === 'prices' && <PricesPage openReceipt={openReceipt} />}
      {activePage === 'stock' && <StockPage />}
      {activePage === 'insights' && <InsightsPage />}
      {activePage === 'categories' && <CategoriesPage />}
      {activePage === 'upload' && <section className="upload-page" id="inicio">
        <div className="eyebrow"><span className="eyebrow-line" /> ORGANIZAÇÃO DA CASA, UM DOCUMENTO DE CADA VEZ</div>
        <h1>Envie seus <em>comprovantes.</em></h1>
        <p className="intro">Adicione notas e recibos para manter tudo organizado em um só lugar.</p>
        <div className={`dropzone ${dragging ? 'dropzone-active' : ''}`} onDragEnter={(event) => { event.preventDefault(); setDragging(true); }} onDragOver={(event) => event.preventDefault()} onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node)) setDragging(false); }} onDrop={onDrop}>
          <input ref={inputRef} className="visually-hidden" type="file" accept="image/jpeg,image/png,image/gif,image/webp,image/heic,image/heif,.heic,.heif,application/pdf" multiple onChange={onInput} aria-label="Selecionar imagens ou PDFs" />
          <div className="upload-icon"><CloudUpload size={27} strokeWidth={1.65} /></div>
          <h2>{dragging ? 'Solte os arquivos aqui' : 'Arraste seus arquivos para cá'}</h2>
          <p>ou <button className="text-button" type="button" onClick={() => inputRef.current?.click()}>escolha no dispositivo</button></p>
          <div className="format-hint"><span>PDF</span><span>JPG</span><span>PNG</span><span>HEIC</span><i /> Até 10 MB por arquivo</div>
        </div>
        <div className="privacy-note"><ShieldCheck size={17} /><span>Seus documentos são enviados com segurança e usados apenas para organizar suas contas.</span></div>
        {notice && <p className="notice" role="status">{notice}</p>}
        {items.length > 0 && <section className="file-section" aria-label="Arquivos selecionados"><div className="file-section-head"><div><h2>Seus arquivos <span className="count">{items.length}</span></h2><p>Confira antes de enviar</p></div><button className="clear-button" type="button" disabled={busy} onClick={() => setItems((all) => all.filter((item) => item.status === 'success'))}>Limpar lista</button></div>
          <ul className="file-list">{items.map((item) => <li className="file-row" key={item.id}><div className={`file-icon ${item.file.type === 'application/pdf' ? 'pdf-icon' : ''}`}>{item.file.type === 'application/pdf' ? <FileText size={19} /> : <FileImage size={19} />}</div><div className="file-info"><div className="file-name" title={item.file.name}>{item.file.name}</div><div className="file-meta">{formatSize(item.file.size)}{item.status === 'uploading' && <span className="status-label">Enviando…</span>}{item.status === 'processing' && <span className="status-label">Analisando…</span>}{item.status === 'success' && <span className="success-label">Enviado</span>}{item.status === 'error' && <span className="error-label">{item.message || 'Erro no envio'}</span>}</div>{item.processingMessage && <div className="file-meta status-label">{item.processingMessage}</div>}{(item.status === 'uploading' || item.status === 'processing') && <div className="progress-track"><span style={{ width: `${item.progress}%` }} /></div>}</div><div className="file-trailing">{item.status === 'success' ? <span className="success-check" aria-label="Enviado"><Check size={17} /></span> : item.status === 'uploading' || item.status === 'processing' ? <LoaderCircle className="spin" size={18} aria-label={item.status === 'processing' ? 'Analisando' : 'Enviando'} /> : <button className="remove-button" type="button" aria-label={`Remover ${item.file.name}`} disabled={busy} onClick={() => remove(item.id)}><X size={17} /></button>}</div></li>)}</ul>
          <button className="submit-button" type="button" onClick={upload} disabled={!pending || busy}>{busy ? <><LoaderCircle size={17} className="spin" /> Enviando arquivos…</> : <><UploadCloud size={18} /> Enviar {items.filter((item) => item.status === 'queued' || item.status === 'error').length || ''} {items.filter((item) => item.status === 'queued' || item.status === 'error').length === 1 ? 'arquivo' : 'arquivos'}</>}</button>
          {items.some((item) => item.status === 'success') && !pending && <p className="all-done" role="status"><Check size={16} /> Envio concluído. Veja o status da análise em cada arquivo.</p>}
        </section>}
        <footer className="page-footer"><span><ShieldCheck size={14} /> PRIVACIDADE EM PRIMEIRO LUGAR</span><span>Feito para simplificar a vida em casa</span></footer>
      </section>}
    </div>
  );
}
