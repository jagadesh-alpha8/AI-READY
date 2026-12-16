import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Empty, ErrorState, Loading, Notice, PageHeading, PageLink, Panel, Pill, Stat, Table } from '../components/ui';
import { useResource } from '../hooks/useResource';
import { getAssignedWork, listAssignedWork, uploadAssignedGapEvidence, type AssignedItem, type AssignedList } from '../services/assignedWork';
import { errorMessage } from '../utils/errors';
import { date, humanize, valueText } from '../utils/format';

const FILTERS = [
  { key: '', label: 'All' },
  { key: 'conflict', label: 'Conflicts' },
  { key: 'fact', label: 'Facts' },
  { key: 'other', label: 'Documents and other gaps' },
] as const;

/**
 * Documents › Assigned to you (16 Dec 2026): the facts and gaps, conflicts included, that InGage assigned to the
 * signed-in IQAC Coordinator. The server lists and opens only those (GET /assigned-to-me); the rest of the sprint's
 * facts and gaps stay with InGage (Q6), and InGage decides the value. Here the coordinator sees what was assigned,
 * the values and where each was found, and sends a document.
 */
export function AssignedToMe() {
  const [params, setParams] = useSearchParams();
  const filter = params.get('show') || '';
  const state = params.get('state') ?? 'open';
  const chosen = params.get('item') || '';
  const query = filter === 'fact' ? { kind: 'fact' } : filter === 'conflict' || filter === 'other' ? { type: filter } : {};
  const list = useResource<AssignedList>(() => listAssignedWork({ ...query, state }), `assigned-work:${filter}:${state}`);
  const set = (next: Record<string, string>) => {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(next)) { if (v) p.set(k, v); else p.delete(k); }
    setParams(p);
  };
  const c = list.data?.counts;
  const [kind, id] = chosen.split(':') as ['fact' | 'gap', string];

  return (
    <>
      <PageHeading page="assignedwork" />
      <div className="stat-grid compact-stats">
        <Stat label="Open" value={c ? c.open : '—'} note="Assigned to you, not settled yet" />
        <Stat label="Conflicts" value={c ? c.open_conflicts : '—'} note="Values that disagree" />
        <Stat label="Facts" value={c ? c.open_facts : '—'} note="Values to check" />
        <Stat label="Documents and other gaps" value={c ? c.open_other : '—'} note="Missing documents and other gaps" />
      </div>
      <div className="assigned-filters" role="group" aria-label="Show">
        {FILTERS.map((f) => (
          <button key={f.key} className={filter === f.key ? 'primary-action' : 'secondary-button'} aria-pressed={filter === f.key}
            onClick={() => set({ show: f.key, item: '' })}>{f.label}</button>
        ))}
        <label className="assigned-settled">
          <input type="checkbox" checked={state !== 'open'} onChange={(e) => set({ state: e.target.checked ? 'all' : '', item: '' })} /> Include settled items
        </label>
      </div>
      {chosen && id && <ItemPanel key={chosen} kind={kind} id={id} onClose={() => set({ item: '' })} onChanged={() => void list.refetch()} />}
      {list.loading && !list.data ? <Loading /> : list.error ? <ErrorState error={list.error} onRetry={() => void list.refetch()} /> :
        !list.data?.results.length ? (
          <Empty title="Nothing is assigned to you">When InGage assigns you a fact or a conflict to look at, it appears here.</Empty>
        ) : (
          <Table columns={['Item', 'Type', 'Area', 'Due', 'Status', '']}>
            {list.data.results.map((i) => (
              <tr key={`${i.kind}:${i.id}`} className={chosen === `${i.kind}:${i.id}` ? 'selected' : undefined}>
                <td><strong>{i.title}</strong></td>
                <td><Pill tone={i.type === 'conflict' ? 'warn' : 'neutral'} label={i.type_label} /></td>
                <td>{i.area || '—'}</td>
                <td>{i.due_date ? date(i.due_date) : '—'}</td>
                <td><Pill tone={i.open ? 'warn' : 'good'} label={i.open ? 'Open' : i.status_label} /></td>
                <td><button className="secondary-button" onClick={() => set({ item: `${i.kind}:${i.id}` })}>Open</button></td>
              </tr>
            ))}
          </Table>
        )}
    </>
  );
}

function ItemPanel({ kind, id, onClose, onChanged }: { kind: 'fact' | 'gap'; id: string; onClose: () => void; onChanged: () => void }) {
  const item = useResource<AssignedItem>(() => getAssignedWork(kind, id), `assigned-work-item:${kind}:${id}`);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const i = item.data;
  if (item.loading && !i) return <Loading />;
  if (item.error) return <ErrorState error={item.error} onRetry={() => void item.refetch()} />;
  if (!i) return null;
  const send = async () => {
    if (!file) return;
    setBusy(true); setMsg(null);
    try {
      const res = await uploadAssignedGapEvidence(i.id, file);
      item.setData(res.data.item);
      setFile(null);
      setMsg({ tone: 'success', text: res.data.reused ? 'This document was already sent; it is now linked to this item.' : 'Sent. It is read like any document, then InGage reviews it.' });
      onChanged();
    } catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); } finally { setBusy(false); }
  };
  return (
    <Panel title={i.title} sub={`${i.type_label}${i.area ? ` · ${i.area}` : ''}${i.due_date ? ` · due ${date(i.due_date)}` : ''}`}
      actions={<button className="secondary-button" onClick={onClose}>Close</button>}>
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      {i.note && <p><b>From {i.assigned_by || 'InGage'}:</b> {i.note}</p>}
      {i.description && <p className="muted">{i.description}</p>}
      {!!i.values?.length && (
        <Table columns={[i.values.length > 1 ? 'Value' : 'Value found', 'Document', 'Page', 'What it says']}>
          {i.values.map((v, n) => (
            <tr key={n}>
              <td><strong>{v.side ? `${v.side}: ` : ''}{valueText(v.value)}</strong></td>
              <td>{v.document_name || '—'}</td>
              <td>{v.page || '—'}</td>
              <td>{v.snippet ? <small className="cell-sub quote">“{v.snippet}”</small> : '—'}</td>
            </tr>
          ))}
        </Table>
      )}
      <p className="muted assigned-status">Status: {i.open ? 'open' : humanize(i.status_label || i.status)}. InGage settles it once your document is in.</p>
      {i.open && (i.can_upload_evidence ? (
        <div className="upload-zone evidence-upload assigned-upload" onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => { e.preventDefault(); setFile(e.dataTransfer.files?.[0] || null); }}>
          <div>
            <strong>Send the document</strong>
            <span>Drop a file here, or choose one. It is read like any document, then InGage reviews it.</span>
            <div className="upload-controls">
              <input type="file" className="sr-only" id={`assigned-file-${i.id}`}
                onChange={(e) => { setFile(e.target.files?.[0] || null); e.target.value = ''; }} />
              <label htmlFor={`assigned-file-${i.id}`} className="secondary-button as-button">{file ? 'Choose another file' : 'Choose a file'}</label>
              <button className="primary-action" disabled={!file || busy} onClick={() => void send()}>{busy ? 'Sending…' : 'Send document'}</button>
            </div>
            {file && <p className="evidence-file">{file.name} <button type="button" className="link-button" onClick={() => setFile(null)}>Remove</button></p>}
          </div>
        </div>
      ) : (
        <p>Send the document that shows the right {i.values && i.values.length > 1 ? 'value' : 'value or its source'} under{' '}
          <PageLink to="uploads" className="">Documents</PageLink>, and mention “{i.title}” so InGage can link it.</p>
      ))}
    </Panel>
  );
}
