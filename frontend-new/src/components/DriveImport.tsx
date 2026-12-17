import { useState } from 'react';
import { ActionDialog, ErrorState, Loading, Notice, Panel, Pill, Table } from './ui';
import { usePolling, useResource } from '../hooks/useResource';
import { useAccess } from '../hooks/useAccess';
import { resumeDriveImport, listDriveImports, startDriveImport, stopDriveImport } from '../services/documents';
import type { DriveImportJob } from '../types/workflow';
import { errorMessage } from '../utils/errors';
import { dateTime } from '../utils/format';

const DRIVE_ACTIVE = new Set(['pending', 'scanning', 'downloading']);

/**
 * Import from Google Drive, beside the manual upload on Documents (17 Dec 2026; it was on Processing control, which
 * only staff open). A link-shared folder is scanned and its files are added to the assessment
 * (POST /sprints/{id}/drive-import-jobs, CanContribute: the same people who may upload).
 */
export function DriveImportButton({ onOpen, label = 'Import from Google Drive', primary = false }: { onOpen: () => void; label?: string; primary?: boolean }) {
  return <button type="button" className={primary ? 'primary-action' : 'secondary-button'} onClick={onOpen}>{label}</button>;
}

/** The imports of this assessment, refreshed while one runs; `onImported` refreshes the page's documents too. */
export function useDriveImports(sprintId: string, onImported?: () => void) {
  const drive = useResource<DriveImportJob[]>(() => listDriveImports(sprintId), `drive:${sprintId}`);
  const active = (drive.data || []).some((j) => DRIVE_ACTIVE.has(j.status));
  usePolling(() => { void drive.refetch(); onImported?.(); }, active);
  return drive;
}

/** A link-shared folder only (17 Dec 2026): the server reads it as InGage's Google service account, so nobody signs in. */
export function DriveImportDialog({ sprintId, onStarted, onClose }: { sprintId: string; onStarted: () => void; onClose: () => void }) {
  return (
    <ActionDialog title="Import from Google Drive" confirmLabel="Start import"
      description="Share the folder as “Anyone with the link can view”. Files already in this assessment are skipped, so the same link can be pasted again to continue."
      fields={[{ name: 'url', label: 'Folder link', required: true, placeholder: 'https://drive.google.com/drive/folders/…' }]}
      onSubmit={async (v) => { await startDriveImport(sprintId, v.url.trim(), false); onStarted(); }}
      onClose={onClose} />
  );
}

/** The imports so far; nothing at all until the first import, so the page stays as it was for those who never use it. */
export function DriveImportList({ sprintId, drive }: { sprintId: string; drive: ReturnType<typeof useDriveImports> }) {
  const [msg, setMsg] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [stopping, setStopping] = useState('');
  const { user } = useAccess();
  const resume = async (id: string) => {
    setStopping(id);
    try { await resumeDriveImport(sprintId, id); await drive.refetch(); setMsg(null); }
    catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); }
    finally { setStopping(''); }
  };
  if (!drive.loading && !drive.error && !drive.data?.length) return null;
  const stop = async (j: DriveImportJob) => {
    // Waiting to retry is normal: Google sometimes pauses downloads and the import carries on by itself.
    if (!window.confirm(j.error_message
      ? 'This import is waiting to retry and will continue by itself. Stop it anyway? Files already imported stay, and you can resume later.'
      : 'Stop this import? Files already imported stay, and you can resume later.')) return;
    const id = j.id;
    setStopping(id);
    try { await stopDriveImport(sprintId, id); await drive.refetch(); setMsg({ tone: 'success', text: 'Import stopped.' }); }
    catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); }
    finally { setStopping(''); }
  };
  return (
    <Panel title="Google Drive imports" sub="A stopped import can be resumed: files already imported are skipped.">
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      {drive.loading && !drive.data ? <Loading /> : drive.error ? <ErrorState error={drive.error} onRetry={() => void drive.refetch()} /> : (
        <Table columns={['Folder', 'Started', 'Scanned', 'Imported', 'Status', '']}>
          {drive.data!.map((j) => (
            <tr key={j.id}>
              <td className="source-cell"><span className="clamp-2" title={j.drive_url}>{j.drive_url}</span>{DRIVE_ACTIVE.has(j.status) && j.error_message && <small className="cell-sub">{j.error_message}</small>}</td>
              <td>{dateTime(j.created_at)}</td>
              <td>{j.files_scanned}{j.scan_limit_reached && <small className="cell-sub">Scan limit reached</small>}</td>
              <td>{j.files_imported}</td>
              <td>{j.status === 'scanning' && j.error_message ? 'Waiting to retry' : <Pill status={j.status} />}
                {j.status === 'failed' && <small className="cell-sub">{j.error_message}</small>}</td>
              <td>{DRIVE_ACTIVE.has(j.status) && (
                <button className="secondary-button" disabled={!!stopping} onClick={() => void stop(j)}>{stopping === j.id ? 'Stopping…' : 'Stop'}</button>
              )}{user?.id === j.created_by && ['cancelled', 'failed'].includes(j.status) && (
                <button className="secondary-button" disabled={!!stopping} onClick={() => void resume(j.id)}>Resume</button>
              )}</td>
            </tr>
          ))}
        </Table>
      )}
    </Panel>
  );
}
