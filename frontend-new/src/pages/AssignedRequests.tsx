import { useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Empty, ErrorState, Loading, Notice, PageHeading, Panel, Pill, Table } from '../components/ui';
import { useResource } from '../hooks/useResource';
import { getAssignedEvidence, listAssignedEvidence, submitAssignedEvidence } from '../services/evidenceRequests';
import type { AssignedEvidenceRequest } from '../types/workflow';
import { errorMessage } from '../utils/errors';
import { date } from '../utils/format';

/**
 * Documents › Requested from you (flow audit, Section B, 16 Dec 2026): the evidence requests assigned to the signed-in
 * IQAC Coordinator. The server lists and opens only those (GET /evidence-requests/assigned); a link to anyone else's
 * request, or to one reassigned away, opens nothing. Sending evidence starts the usual processing; InGage reviews it.
 */
export function AssignedRequests() {
  const [params, setParams] = useSearchParams();
  const chosen = params.get('request') || '';
  const list = useResource<AssignedEvidenceRequest[]>(listAssignedEvidence, 'assigned-evidence');
  const open = (id: string) => setParams(id ? { request: id } : {});

  return (
    <>
      <PageHeading page="assigned" />
      {chosen && <RequestPanel key={chosen} id={chosen} onClose={() => open('')} onSent={() => void list.refetch()} />}
      {list.loading && !list.data ? <Loading /> : list.error ? <ErrorState error={list.error} onRetry={() => void list.refetch()} /> :
        !list.data?.length ? (
          <Empty title="Nothing is requested from you">When InGage asks you for evidence, the request appears here and under the bell at the top.</Empty>
        ) : (
          <Table columns={['What is needed', 'For', 'Due', 'Status', '']}>
            {list.data.map((r) => (
              <tr key={r.id} className={r.id === chosen ? 'selected' : undefined}>
                <td>{r.evidence_needed || r.description}</td>
                <td>{r.fact_field_name}</td>
                <td>{r.due_date ? date(r.due_date) : '—'}{r.overdue && <> <Pill tone="bad" label="Overdue" /></>}</td>
                <td><Pill status={r.status} label={r.status_label} /></td>
                <td><button className="secondary-button" onClick={() => open(r.id)}>{r.can_submit ? 'Send evidence' : 'Open'}</button></td>
              </tr>
            ))}
          </Table>
        )}
    </>
  );
}

function RequestPanel({ id, onClose, onSent }: { id: string; onClose: () => void; onSent: () => void }) {
  const req = useResource<AssignedEvidenceRequest>(() => getAssignedEvidence(id), `assigned-evidence:${id}`);
  if (req.loading && !req.data) return <Loading />;
  if (req.error) {
    return (
      <Notice tone="warn" onClose={onClose}>
        This request is not assigned to you. It may have been passed to someone else, or the link is wrong.
      </Notice>
    );
  }
  const r = req.data!;
  return (
    <Panel title={r.fact_field_name} sub={r.due_date ? `Due ${date(r.due_date)}${r.overdue ? ' (overdue)' : ''}` : undefined}
      actions={<button className="secondary-button" onClick={onClose}>Close</button>}>
      <dl className="kv">
        <dt>What is needed</dt><dd>{r.evidence_needed || r.description}</dd>
        {r.reason && <><dt>Why</dt><dd>{r.reason}</dd></>}
        <dt>Asked by</dt><dd>{r.requested_by_name || 'InGage'} · {date(r.created_at)}</dd>
        <dt>Status</dt><dd><Pill status={r.status} label={r.status_label} /></dd>
      </dl>
      {r.submissions.length > 0 && (
        <>
          <h3>What you have sent</h3>
          <ul className="plain-list">
            {r.submissions.map((s) => (
              <li key={s.id}>{s.document_filename || s.submitted_text}{s.source_context && <span className="muted"> · {s.source_context}</span>}
                <span className="muted"> · {date(s.created_at)}</span></li>
            ))}
          </ul>
        </>
      )}
      {r.can_submit
        ? <SubmitForm id={r.id} onSent={(fresh) => { req.setData(fresh); onSent(); }} />
        : <p className="muted">InGage is reviewing what you sent. If more is needed, the request comes back to you here.</p>}
    </Panel>
  );
}

function SubmitForm({ id, onSent }: { id: string; onSent: (fresh: AssignedEvidenceRequest) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState('');
  const [source, setSource] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!file && !text.trim()) { setMsg({ tone: 'error', text: 'Choose a file, or write the evidence and its source.' }); return; }
    if (file && text.trim()) { setMsg({ tone: 'error', text: 'Send a file or text, not both.' }); return; }
    if (text.trim() && !source.trim()) { setMsg({ tone: 'error', text: 'Say where the text comes from.' }); return; }
    setBusy(true);
    setMsg(null);
    try {
      const res = await submitAssignedEvidence(id, { file, submitted_text: text.trim(), source_context: source.trim(), note });
      setMsg({ tone: 'success', text: 'Sent. InGage will review it.' });
      onSent(res.data);
    } catch (err) {
      setMsg({ tone: 'error', text: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  };

  return (
    // One column, labels above their fields; the document first, the written alternative after it (16 Dec 2026).
    <form className="evidence-form" onSubmit={(e) => void submit(e)}>
      <h3>Send evidence</h3>
      {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
      <div className="upload-zone evidence-upload" onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => { e.preventDefault(); setFile(e.dataTransfer.files?.[0] || null); }}>
        <div>
          <strong>Attach the document</strong>
          <span>Drop a file here, or choose one. One file per request.</span>
          <div className="upload-controls">
            <input type="file" className="sr-only" id={`evidence-file-${id}`}
              onChange={(e) => { setFile(e.target.files?.[0] || null); e.target.value = ''; }} />
            <label htmlFor={`evidence-file-${id}`} className="secondary-button as-button">{file ? 'Choose another file' : 'Choose a file'}</label>
          </div>
          {file && <p className="evidence-file">{file.name} <button type="button" className="link-button" onClick={() => setFile(null)}>Remove</button></p>}
        </div>
      </div>
      <p className="evidence-or"><span>Or, if there is no document, write the evidence and where it comes from</span></p>
      <label className="field"><span>Evidence</span>
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={4} /></label>
      <label className="field"><span>Source</span>
        <input value={source} onChange={(e) => setSource(e.target.value)} placeholder="For example: HR training register, 2025-26" /></label>
      <label className="field"><span>Note for InGage (optional)</span>
        <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} /></label>
      <div className="button-row"><button className="primary-action" disabled={busy}>{busy ? 'Sending…' : 'Send evidence'}</button></div>
    </form>
  );
}
