import { http, saveBlob } from './http';
import type { ExtractionJob, SprintDocument } from '../types/api';
import type { DriveImportJob } from '../types/workflow';

export const listSprintDocuments = (sprintId: string) => http.get<SprintDocument[]>(`/sprints/${sprintId}/documents`);

export function uploadDocument(sprintId: string, file: File, documentType: string, title = '') {
  const form = new FormData();
  form.append('file', file);
  form.append('document_type', documentType);
  if (title) form.append('title', title);
  return http.post<SprintDocument>(`/sprints/${sprintId}/upload-file`, form);
}

export async function downloadDocument(id: string, filename: string) {
  const res = await http.get<Blob>(`/documents/${id}/download`, { responseType: 'blob' });
  saveBlob(res.data, filename);
}

/** Deletes the record and its stored file (uploader, or a quality lead for anyone's document). */
export const deleteDocument = (id: string) => http.delete(`/documents/${id}`);
export const updateDocument = (id: string, body: { title?: string; document_type?: string }) =>
  http.patch<SprintDocument>(`/documents/${id}`, body);
/** A person settles the AI category: a checklist slug, or null for "not a checklist document". */
export const confirmDocumentCategory = (id: string, category: string | null) =>
  http.post<SprintDocument>(`/documents/${id}/confirm-category`, { category });

// --- Google Drive import (public link-shared folder) ---
export const listDriveImports = (sprintId: string) => http.get<DriveImportJob[]>(`/sprints/${sprintId}/drive-import-jobs`);
export const startDriveImport = (sprintId: string, driveUrl: string, useOAuth = false) =>
  http.post<DriveImportJob>(`/sprints/${sprintId}/drive-import-jobs`, { drive_url: driveUrl, use_oauth: useOAuth });
export const driveConnection = () => http.get<{ enabled: boolean; connected: boolean }>('/drive/oauth');
export const connectDrive = () => http.post<{ url: string }>('/drive/oauth');
export const disconnectDrive = () => http.delete('/drive/oauth');
export const resumeDriveImport = (sprintId: string, jobId: string) =>
  http.post<DriveImportJob>(`/sprints/${sprintId}/drive-import-jobs/${jobId}/resume`);
export const stopDriveImport = (sprintId: string, jobId: string) =>
  http.post<DriveImportJob>(`/sprints/${sprintId}/drive-import-jobs/${jobId}/stop`);

// --- extraction ---
export const listExtractionJobs = (sprintId: string) => http.get<ExtractionJob[]>(`/sprints/${sprintId}/extraction-jobs`);
/** No ids: every eligible (uploaded / failed) document of the sprint. */
export const startExtraction = (sprintId: string, documentIds?: string[]) =>
  http.post<ExtractionJob[]>(`/sprints/${sprintId}/extraction-jobs`,
    documentIds && documentIds.length ? { document_ids: documentIds } : undefined);
export const cancelSprintExtraction = (sprintId: string) =>
  http.post<{ cancelled_count: number }>(`/extraction-jobs/sprints/${sprintId}/cancel`);
/** Re-run every document of the sprint that is not completed. */
export const processIncomplete = (sprintId: string) =>
  http.post<ExtractionJob[]>(`/extraction-jobs/sprints/${sprintId}/process-incomplete`);
export const getExtractionJob = (id: string) => http.get<ExtractionJob>(`/extraction-jobs/${id}`);
export const cancelExtractionJob = (id: string) => http.post<ExtractionJob>(`/extraction-jobs/${id}/cancel`);
/** Run a failed or stopped job again, as the same row. */
export const processExtractionJob = (id: string) => http.post<ExtractionJob>(`/extraction-jobs/${id}/process`);
export const deleteExtractionJob = (id: string) => http.delete(`/extraction-jobs/${id}`);

/**
 * Opens a stored document in a new tab through the same authenticated download (Assessment Evidence, 16 Dec 2026),
 * at the cited page for a PDF (#page=N). The tab opens inside the click so a popup blocker allows it; it is closed
 * again if the file can't be fetched. Throws the request error (403, 404) to the caller.
 */
export async function openDocument(id: string, mime: string, page?: number | null) {
  const tab = window.open('', '_blank');
  if (!tab) throw new Error('preview-blocked');
  try {
    tab?.document.write('<!doctype html><title>Opening the document</title><p style="font:16px system-ui,sans-serif;margin:40px;color:#26332c">Opening the document…</p>');
    const res = await http.get<Blob>(`/documents/${id}/download`, { responseType: 'blob' });
    const blob = mime ? new Blob([res.data], { type: mime }) : res.data;
    const url = URL.createObjectURL(blob) + (page && /pdf/.test(mime) ? `#page=${page}` : '');
    tab.location.href = url;
    setTimeout(() => URL.revokeObjectURL(url.split('#')[0]), 5 * 60_000);
  } catch (e) {
    tab?.close();
    throw e;
  }
}
