import { useRef, useState, type DragEvent } from 'react';
import { RequireSprint } from '../components/RequireSprint';
import { ActionDialog, CheckItem, Empty, ErrorState, Loading, Notice, PageHeading, PageLink, Panel, Pill, Table } from '../components/ui';
import { useAccess } from '../hooks/useAccess';
import { usePolling, useResource } from '../hooks/useResource';
import {
  cancelExtractionJob, cancelSprintExtraction, confirmDocumentCategory, deleteDocument, deleteExtractionJob, downloadDocument, listExtractionJobs,
  listSprintDocuments, processExtractionJob, processIncomplete, startExtraction, updateDocument, uploadDocument,
} from '../services/documents';
import type { ExtractionJob, Sprint, SprintDocument } from '../types/api';
import { errorMessage } from '../utils/errors';
import { useJourney } from '../workspace/journey';
import { DriveImportButton, DriveImportDialog, DriveImportList, useDriveConnection, useDriveImports } from '../components/DriveImport';

/** The evidence-pack checklist slugs the backend classifies against (apps.documents.constants.DRIVE_IMPORT_CHECKLIST),
 * with the server's own labels, so the menu and the table name a type the same way (Documents-13, 4 Dec 2026). */
const DOCUMENT_TYPES = [
  { type: 'naac_ssr', label: 'NAAC SSR / Latest Self-Study Report' },
  { type: 'aqar_report', label: 'AQAR / Annual Quality Assurance Report' },
  { type: 'aicte_approval', label: 'AICTE Approval / University Affiliation' },
  { type: 'faculty_master', label: 'Faculty Master List & Qualifications' },
  { type: 'student_strength', label: 'Student Enrolment & Strength Report' },
  { type: 'placement_report', label: 'Placement & Industry Internship Report' },
  { type: 'syllabi_curriculum', label: 'Syllabi & BOS Curriculum Minutes' },
  { type: 'lab_inventory', label: 'Lab Infrastructure & Software Inventory' },
  { type: 'research_publications', label: 'Research Publications & Patents Log' },
  { type: 'ai_policy_doc', label: 'Institutional AI Strategy & Policy' },
  { type: 'unclassified', label: 'Other, or not sure' },
];

const ACTIVE_JOB = new Set(['pending', 'running', 'retrying']);
const PAGE_SIZE = 25;

/** A document's type in the menu's words ("Other, or not sure" for one not yet classified). */
const typeName = (d: SprintDocument) => {
  const label = d.ai_document_type_label || d.document_type_label;
  return !label || label === 'Unclassified' ? 'Other, or not sure' : label;
};

export function Uploads() {
  return <RequireSprint>{(sprint) => <UploadsBody sprint={sprint} />}</RequireSprint>;
}

function UploadsBody({ sprint }: { sprint: Sprint }) {
  const { can, staff } = useAccess();
  const journey = useJourney(sprint);
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const docs = useResource<SprintDocument[]>(() => listSprintDocuments(sprint.id), sprint.id);
  const jobs = useResource<ExtractionJob[]>(() => listExtractionJobs(sprint.id), sprint.id);
  const [docType, setDocType] = useState('unclassified');
  const [busy, setBusy] = useState('');
  const [msg, setMsg] = useState<{ tone: 'success' | 'error' | 'info'; text: string } | null>(null);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const [editing, setEditing] = useState<{ doc: SprintDocument; kind: 'edit' | 'category' | 'delete' } | null>(null);
  const typeOptions = DOCUMENT_TYPES.map((t) => ({ value: t.type, label: t.label }));
  const google = useDriveConnection();
  const drive = useDriveImports(sprint.id, () => void docs.refetch());
  const [importing, setImporting] = useState(false);

  const active = (jobs.data || []).filter((j) => ACTIVE_JOB.has(j.status));
  usePolling(() => { void jobs.refetch(); void docs.refetch(); }, active.length > 0);
  const waiting = (docs.data || []).filter((d) => d.status === 'uploaded' || d.status === 'failed').length;

  const upload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setBusy('upload');
    setMsg(null);
    const failures: string[] = [];
    for (const file of Array.from(files)) {
      try { await uploadDocument(sprint.id, file, docType); } catch (e) { failures.push(`${file.name}: ${errorMessage(e)}`); }
    }
    setBusy('');
    await docs.refetch();
    setMsg(failures.length
      ? { tone: 'error', text: `${files.length - failures.length} uploaded, ${failures.length} failed. ${failures.join(' ')}` }
      : { tone: 'success', text: `${files.length} file${files.length === 1 ? '' : 's'} uploaded. Press Process to have ${files.length === 1 ? 'it' : 'them'} read.` });
    if (input.current) input.current.value = '';
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    if (can('documents.contribute')) void upload(e.dataTransfer.files);
  };

  const run = async (fn: () => Promise<unknown>, ok: string, key: string) => {
    setBusy(key);
    setMsg(null);
    try { await fn(); setMsg({ tone: 'success', text: ok }); await Promise.all([jobs.refetch(), docs.refetch()]); }
    catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); }
    finally { setBusy(''); }
  };

  return (
    <>
      <PageHeading page="uploads" actions={can('documents.contribute') && (
        <>
          {/* Staff tools (4 Dec 2026): a college sends its documents and presses Process; the rest is ours. */}
          {staff && <PageLink to="processing">Processing control</PageLink>}
          {active.length > 0 && <button className="secondary-button" disabled={!!busy} onClick={() => void run(() => cancelSprintExtraction(sprint.id), 'Processing stopped.', 'stop')}>Stop processing</button>}
          {staff && <button className="secondary-button" disabled={!!busy || active.length > 0} title="Re-run every document that is not completed"
            onClick={() => void run(() => processIncomplete(sprint.id), 'Incomplete documents queued again.', 'incomplete')}>Re-run incomplete</button>}
          <button className="primary-action" disabled={!!busy || waiting === 0} onClick={() => void run(() => startExtraction(sprint.id), 'Processing started. Progress updates every few seconds.', 'start')}>
            {busy === 'start' ? 'Starting…' : `Process ${waiting || ''} document${waiting === 1 ? '' : 's'}`}
          </button>
        </>
      )} />
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      <div className="content-grid">
        <Panel>
          {!staff && journey.shown.id ? (
            // After the Stage 1 result a document sent here is not read into it (Documents-14): one door, named.
            <div className="docs-after">
              <strong>Your documents have been read for the {journey.final ? 'final' : 'Stage 1'} result.</strong>
              <p className="muted">{journey.final
                ? 'Documents for the next assessment can be sent when it starts.'
                : <>To send something we missed, use <PageLink to="missed">Assessment › Send a document we missed</PageLink>. It is read against the areas you choose and counts towards your final result.</>}</p>
            </div>
          ) : can('documents.contribute') ? (
            // Two columns (17 Dec 2026): files from this computer on the left, a Google Drive folder on the right.
            <div className={`upload-zone upload-split ${drag ? 'drag' : ''}`} onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={onDrop}>
              <div className="upload-col">
                <div className="upload-icon" aria-hidden="true">⇧</div>
                <strong>Drop your documents here</strong>
                <span>PDF, DOCX, XLSX, CSV and images</span>
                <div className="upload-controls">
                  <label className="field inline"><span>Document type</span>
                    <select value={docType} onChange={(e) => setDocType(e.target.value)}>
                      {DOCUMENT_TYPES.map((t) => <option key={t.type} value={t.type}>{t.label}</option>)}
                    </select>
                  </label>
                  <input ref={input} type="file" multiple className="sr-only" id="file-input" onChange={(e) => void upload(e.target.files)} />
                  <label htmlFor="file-input" className="primary-action as-button">{busy === 'upload' ? 'Uploading…' : 'Choose files'}</label>
                </div>
              </div>
              <div className="upload-divider" aria-hidden="true"><span>or</span></div>
              <div className="upload-col">
                <div className="upload-icon" aria-hidden="true">
                  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /><path d="M12 11v5M9.5 13.5 12 16l2.5-2.5" /></svg>
                </div>
                <strong>Import from Google Drive</strong>
                <span>{google.connected ? 'Google Drive connected. Paste a folder your account can read.' : 'Use a public folder link or connect your account for private folders.'}</span>
                <div className="upload-controls"><DriveImportButton primary label="Paste folder link" onOpen={() => setImporting(true)} />{google.controls}</div>
              </div>
            </div>
          ) : <p className="muted">Your role can view documents but not upload.</p>}
        </Panel>
        <Panel title="How your documents are handled">
          <div className="check-list plain-ticks">
            <CheckItem done>Your original file is kept as you sent it</CheckItem>
            <CheckItem done>Everything read from it keeps its document and page</CheckItem>
            <CheckItem done>The same file is not read twice in one assessment</CheckItem>
            <CheckItem done>Only your institution's team and InGage can see it</CheckItem>
          </div>
        </Panel>
      </div>
      <DriveImportList connected={google.connected} sprintId={sprint.id} drive={drive} />
      {active.length > 0 && (
        <Panel title="Processing now" sub={`${active.length} document(s) in the pipeline`}>
          {active.map((j) => (
            <div key={j.id} className="bar-row">
              <span title={j.document_filename}>{j.document_filename}</span>
              <div className="bar-track" role="progressbar" aria-valuenow={j.progress_percentage} aria-valuemin={0} aria-valuemax={100}><div className="bar-fill" style={{ width: `${j.progress_percentage}%` }} /></div>
              <b>{j.progress_percentage}%</b>
            </div>
          ))}
        </Panel>
      )}
      <h2 className="section-title">Documents</h2>
      {docs.loading && !docs.data ? <Loading /> : docs.error ? <ErrorState error={docs.error} onRetry={() => void docs.refetch()} /> :
        !docs.data?.length ? <Empty title="No documents uploaded">Send your documents above to begin.</Empty> : (() => {
          // Search and pages (Documents-12): 326 rows on one page with four buttons on each was an admin screen.
          const q = query.trim().toLowerCase();
          const found = docs.data.filter((d) => !q || d.original_filename.toLowerCase().includes(q) || typeName(d).toLowerCase().includes(q));
          const pages = Math.max(1, Math.ceil(found.length / PAGE_SIZE));
          const at = Math.min(page, pages - 1);
          return (
            <>
              <div className="toolbar docs-toolbar">
                <label className="search-box"><span className="sr-only">Search the documents by name or type</span>
                  <input type="search" value={query} placeholder="Search by file name or type" onChange={(e) => { setQuery(e.target.value); setPage(0); }} /></label>
                <span className="muted">{q ? `${found.length} of ${docs.data.length} documents` : `${docs.data.length} documents`}</span>
              </div>
              <Table columns={['File', 'Type', 'Pages', 'Status', '']}>
                {found.slice(at * PAGE_SIZE, at * PAGE_SIZE + PAGE_SIZE).map((d) => {
                  const job = (jobs.data || []).find((j) => j.document_id === d.id);
                  // One status column (Documents-12): "Read" once a document has been read, else what is happening.
                  const state = job ? (job.status === 'failed' ? job.error_message || 'Could not be read' : job.status === 'completed' ? 'Read' : job.current_step_label || 'Being read')
                    : d.processing_status === 'processed' || d.status === 'processed' ? 'Read' : d.status === 'failed' ? 'Could not be read' : 'Waiting to be read';
                  return (
                    <tr key={d.id}>
                      <td><strong>{d.original_filename}</strong><small className="cell-sub">{d.file_size_display}</small></td>
                      <td>{typeName(d)}</td>
                      <td>{d.page_count ?? '—'}</td>
                      <td><Pill tone={state === 'Read' ? 'good' : state.startsWith('Could not') ? 'bad' : 'warn'} label={state} /></td>
                      <td>
                        <div className="row-actions nowrap">
                          <button className="secondary-button" onClick={() => void downloadDocument(d.id, d.original_filename).catch((e) => setMsg({ tone: 'error', text: errorMessage(e) }))}>Download</button>
                          {can('documents.contribute') && job && job.status === 'failed' && <button className="secondary-button" disabled={!!busy} onClick={() => void run(() => processExtractionJob(job.id), `${d.original_filename}: processing again.`, `retry:${job.id}`)}>Retry</button>}
                          {can('documents.contribute') && job && ACTIVE_JOB.has(job.status) && <button className="secondary-button" disabled={!!busy} onClick={() => void run(() => cancelExtractionJob(job.id), `${d.original_filename}: stopped.`, `cancel:${job.id}`)}>Stop</button>}
                          {can('documents.contribute') && (
                            <details className="row-menu">
                              <summary className="secondary-button" aria-label={`More for ${d.original_filename}`}>More</summary>
                              <div className="row-menu-list">
                                <button type="button" onClick={() => setEditing({ doc: d, kind: 'edit' })}>Rename or change type</button>
                                {staff && <button type="button" title={`AI category: ${d.ai_document_type_label || 'none'} · ${d.classification_status || ''}`} onClick={() => setEditing({ doc: d, kind: 'category' })}>Confirm the category</button>}
                                {staff && job && !ACTIVE_JOB.has(job.status) && job.status !== 'completed' && <button type="button" disabled={!!busy} title="Remove this job record; the document stays" onClick={() => void run(() => deleteExtractionJob(job.id), 'Job record removed.', `deljob:${job.id}`)}>Clear job</button>}
                                <button type="button" className="danger" onClick={() => setEditing({ doc: d, kind: 'delete' })}>Delete</button>
                              </div>
                            </details>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </Table>
              {pages > 1 && (
                <div className="pager" role="navigation" aria-label="Pages of documents">
                  <button className="secondary-button" disabled={at === 0} onClick={() => setPage(at - 1)}>Previous</button>
                  <span className="muted">Page {at + 1} of {pages}</span>
                  <button className="secondary-button" disabled={at >= pages - 1} onClick={() => setPage(at + 1)}>Next</button>
                </div>
              )}
            </>
          );
        })()}
      {editing?.kind === 'edit' && (
        <ActionDialog title={`Edit ${editing.doc.original_filename}`} confirmLabel="Save"
          fields={[
            { name: 'title', label: 'Title', initial: editing.doc.title },
            { name: 'document_type', label: 'Document type', type: 'select', required: true, options: typeOptions, initial: editing.doc.document_type },
          ]}
          onSubmit={async (v) => { await updateDocument(editing.doc.id, { title: v.title, document_type: v.document_type }); await docs.refetch(); setMsg({ tone: 'success', text: 'Document updated.' }); }}
          onClose={() => setEditing(null)} />
      )}
      {editing?.kind === 'category' && (
        <ActionDialog title="Confirm the checklist category" confirmLabel="Confirm category"
          description={<p>AI suggestion: <b>{editing.doc.ai_document_type_label || 'none'}</b> ({editing.doc.classification_status || 'not classified'}). A person's choice settles it.</p>}
          fields={[{ name: 'category', label: 'Category', type: 'select', required: true, initial: editing.doc.document_type,
            options: [...typeOptions.filter((t) => t.value !== 'unclassified'), { value: '__none__', label: 'Not a checklist document' }] }]}
          onSubmit={async (v) => { await confirmDocumentCategory(editing.doc.id, v.category === '__none__' ? null : v.category); await docs.refetch(); setMsg({ tone: 'success', text: 'Category confirmed.' }); }}
          onClose={() => setEditing(null)} />
      )}
      {editing?.kind === 'delete' && (
        <ActionDialog title={`Delete ${editing.doc.original_filename}?`} danger confirmLabel="Delete document"
          description="The record and its stored file are removed. Facts already extracted from it may lose their source."
          fields={[]}
          onSubmit={async () => { await deleteDocument(editing.doc.id); await Promise.all([docs.refetch(), jobs.refetch()]); setMsg({ tone: 'success', text: 'Document deleted.' }); }}
          onClose={() => setEditing(null)} />
      )}
      {importing && (
        <DriveImportDialog connected={google.connected} sprintId={sprint.id} onClose={() => setImporting(false)}
          onStarted={() => { void drive.refetch(); setMsg({ tone: 'success', text: 'Google Drive import started. Its files appear in the list below as they arrive; then press Process.' }); }} />
      )}
    </>
  );
}
