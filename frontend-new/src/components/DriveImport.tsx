import { useState } from 'react';
import { ActionDialog, ErrorState, Loading, Notice, Panel, Pill, Table } from './ui';
import { usePolling, useResource } from '../hooks/useResource';
import { listDriveImports, startDriveImport, stopDriveImport } from '../services/documents';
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

export function DriveImportDialog({ sprintId, onStarted, onClose }: { sprintId: string; onStarted: () => void; onClose: () => void }) {
  return (
    <ActionDialog title="Import from Google Drive" confirmLabel="Start import"
      description="Share the folder as 'Anyone with the link can view'. Files already in this assessment are skipped."
      fields={[{ name: 'url', label: 'Folder link', required: true, placeholder: 'https://drive.google.com/drive/folders/…' }]}
      onSubmit={async (v) => { await startDriveImport(sprintId, v.url.trim()); onStarted(); }}
      onClose={onClose} />
  );
}

/** The imports so far; nothing at all until the first import, so the page stays as it was for those who never use it. */
export function DriveImportList({ sprintId, drive }: { sprintId: string; drive: ReturnType<typeof useDriveImports> }) {
  const [msg, setMsg] = useState<{ tone: 'success' | 'error'; text: string } | null>(null);
  const [stopping, setStopping] = useState('');
  if (!drive.loading && !drive.error && !drive.data?.length) return null;
  const stop = async (id: string) => {
    setStopping(id);
    try { await stopDriveImport(sprintId, id); await drive.refetch(); setMsg({ tone: 'success', text: 'Import stopped.' }); }
    catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); }
    finally { setStopping(''); }
  };
  return (
    <Panel title="Google Drive imports" sub="A link-shared folder is scanned and its files are added to this assessment">
      {msg && <Notice tone={msg.tone} onClose={() => setMsg(null)}>{msg.text}</Notice>}
      {drive.loading && !drive.data ? <Loading /> : drive.error ? <ErrorState error={drive.error} onRetry={() => void drive.refetch()} /> : (
        <Table columns={['Folder', 'Started', 'Scanned', 'Imported', 'Status', '']}>
          {drive.data!.map((j) => (
            <tr key={j.id}>
              <td className="source-cell"><span className="clamp-2" title={j.drive_url}>{j.drive_url}</span>{j.error_message && <small className="cell-sub">{j.error_message}</small>}</td>
              <td>{dateTime(j.created_at)}</td>
              <td>{j.files_scanned}{j.scan_limit_reached && <small className="cell-sub">Scan limit reached</small>}</td>
              <td>{j.files_imported}</td>
              <td><Pill status={j.status} /></td>
              <td>{DRIVE_ACTIVE.has(j.status) && (
                <button className="secondary-button" disabled={!!stopping} onClick={() => void stop(j.id)}>{stopping === j.id ? 'Stopping…' : 'Stop'}</button>
              )}</td>
            </tr>
          ))}
        </Table>
      )}
    </Panel>
  );
}
