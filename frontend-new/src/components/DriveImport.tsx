import { useEffect, useState } from 'react';
import { ActionDialog, ErrorState, Loading, Notice, Panel, Pill, Table } from './ui';
import { usePolling, useResource } from '../hooks/useResource';
import { useAccess } from '../hooks/useAccess';
import { connectDrive, disconnectDrive, driveConnection, resumeDriveImport, listDriveImports, startDriveImport, stopDriveImport } from '../services/documents';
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

export function useDriveConnection() {
  const { user, can } = useAccess();
  const { data, refetch } = useResource(driveConnection, `google:${user?.id}`, can('documents.contribute'));
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!data?.enabled) return;
    const refresh = () => { void refetch(); };
    window.addEventListener('focus', refresh);
    return () => window.removeEventListener('focus', refresh);
  }, [data?.enabled, refetch]);
  const toggle = async () => {
    setBusy(true);
    setError('');
    const popup = data?.connected ? null : window.open('about:blank', '_blank');
    try {
      if (data?.connected) {
        await disconnectDrive();
        await refetch();
      } else if (popup) {
        popup.opener = null;
        popup.location.replace((await connectDrive()).data.url);
      } else setError('Allow pop-ups to connect Google Drive.');
    } catch (e) {
      popup?.close();
      setError(errorMessage(e));
    } finally { setBusy(false); }
  };
  return { connected: !!data?.connected, controls: data?.enabled && <>
    <button type="button" className="secondary-button" disabled={busy} onClick={() => void toggle()}>
      {data.connected ? 'Disconnect Google Drive' : 'Connect Google Drive'}
    </button>
    {error && <span role="alert">{error}</span>}
  </> };
}

export function DriveImportDialog({ sprintId, connected, onStarted, onClose }: { sprintId: string; connected: boolean; onStarted: () => void; onClose: () => void }) {
  return (
    <ActionDialog title="Import from Google Drive" confirmLabel="Start import"
      description={connected ? 'Your connected Google account must be able to read the folder. Its files will be shared with this assessment.' : 'Share the folder as “Anyone with the link can view”. Existing files are skipped.'}
      fields={[{ name: 'url', label: 'Folder link', required: true, placeholder: 'https://drive.google.com/drive/folders/…' }]}
      onSubmit={async (v) => { await startDriveImport(sprintId, v.url.trim(), connected); onStarted(); }}
      onClose={onClose} />
  );
}

/** The imports so far; nothing at all until the first import, so the page stays as it was for those who never use it. */
export function DriveImportList({ sprintId, drive, connected }: { sprintId: string; connected: boolean; drive: ReturnType<typeof useDriveImports> }) {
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
  const stop = async (id: string) => {
    setStopping(id);
    try { await stopDriveImport(sprintId, id); await drive.refetch(); setMsg({ tone: 'success', text: 'Import stopped.' }); }
    catch (e) { setMsg({ tone: 'error', text: errorMessage(e) }); }
    finally { setStopping(''); }
  };
  return (
    <Panel title="Google Drive imports" sub="Resume with your connected Google account to skip files already imported.">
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
                <button className="secondary-button" disabled={!!stopping} onClick={() => void stop(j.id)}>{stopping === j.id ? 'Stopping…' : 'Stop'}</button>
              )}{connected && user?.id === j.created_by && ['cancelled', 'failed'].includes(j.status) && (
                <button className="secondary-button" disabled={!!stopping} onClick={() => void resume(j.id)}>Resume</button>
              )}</td>
            </tr>
          ))}
        </Table>
      )}
    </Panel>
  );
}
