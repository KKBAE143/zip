import React, { useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { Combine, Download } from 'lucide-react';

import Header from '../components/Header';
import BackendUnavailableNotice from '../components/BackendUnavailableNotice';
import DeleteProjectButton from '../components/DeleteProjectButton';
import { absoluteUrl, api, DocumentDetail, DocumentSummary, MergeValidation, isBackendUnavailableError } from '../lib/api';

export default function MergeAssistant() {
  const navigate = useNavigate();
  const location = useLocation();
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [validation, setValidation] = useState<MergeValidation | null>(null);
  const [merging, setMerging] = useState(false);
  const [backendUnavailable, setBackendUnavailable] = useState(false);

  useEffect(() => {
    const load = async () => {
      try {
        const all = await api.listDocuments({ limit: 200, offset: 0 });
        const ready = all.items.filter((item) => item.part_count > 0);
        setDocuments(ready);
        setBackendUnavailable(false);
        const requested = (location.state as { docId?: string } | null)?.docId;
        setSelectedId(requested || ready[0]?.id || '');
      } catch (error) {
        if (isBackendUnavailableError(error)) {
          setBackendUnavailable(true);
          setDocuments([]);
          setSelectedId('');
          setDetail(null);
          setValidation(null);
        } else {
          console.error('Failed to load merge view documents', error);
        }
      }
    };
    load();
  }, [location.state]);

  const refreshDocuments = async () => {
    try {
      const all = await api.listDocuments({ limit: 200, offset: 0 });
      const ready = all.items.filter((item) => item.part_count > 0);
      setDocuments(ready);
      setBackendUnavailable(false);
      if (selectedId && !ready.some((item) => item.id === selectedId)) {
        setSelectedId(ready[0]?.id || '');
        setDetail(null);
      }
    } catch (error) {
      if (isBackendUnavailableError(error)) {
        setBackendUnavailable(true);
        setDocuments([]);
        setSelectedId('');
        setDetail(null);
        setValidation(null);
        return;
      }
      console.error('Failed to refresh merge documents', error);
    }
  };

  useEffect(() => {
    if (!selectedId) return;
    const load = async () => {
      try {
        const data = await api.getDocument(selectedId);
        const mergeValidation = await api.getMergeValidation(selectedId);
        setDetail(data);
        setValidation(mergeValidation);
        setBackendUnavailable(false);
      } catch (error) {
        if (isBackendUnavailableError(error)) {
          setBackendUnavailable(true);
          setDetail(null);
          setValidation(null);
          return;
        }
        console.error('Failed to load merge detail', error);
      }
    };
    load();
  }, [selectedId]);

  const selectedDocument = useMemo(() => documents.find((item) => item.id === selectedId), [documents, selectedId]);

  const handleMerge = async () => {
    if (!selectedId) return;
    setMerging(true);
    try {
      const result = await api.mergeDocument(selectedId);
      window.open(absoluteUrl(result.download_url), '_blank');
      const refreshed = await api.getDocument(selectedId);
      setDetail(refreshed);
    } catch (error) {
      console.error(error);
      window.alert('Failed to merge parts.');
    } finally {
      setMerging(false);
    }
  };

  return (
    <main className="flex-1 flex flex-col h-full overflow-hidden">
      <Header title="Merge & Download" subtitle="Inspect generated DOCX parts and combine them into a master manuscript file." />

      <div className="flex-1 overflow-y-auto pb-6 px-6 md:px-0 md:pr-2 grid grid-cols-1 xl:grid-cols-[1.2fr_0.8fr] gap-6">
        {backendUnavailable && (
          <div className="xl:col-span-2">
            <BackendUnavailableNotice apiBaseUrl={api.baseUrl} />
          </div>
        )}

        <div className="bg-white rounded-3xl p-8 shadow-sm">
          <div className="flex items-center justify-between mb-6">
            <h2 className="text-xl font-bold">Project Parts</h2>
            <select
              value={selectedId}
              onChange={(event) => setSelectedId(event.target.value)}
              className="px-4 py-2 rounded-xl border border-gray-200 bg-white text-sm"
            >
              {documents.map((document) => (
                <option key={document.id} value={document.id}>
                  {document.filename}
                </option>
              ))}
            </select>
          </div>

          {!detail ? (
            <div className="text-sm text-[#888888]">No merge-ready project selected.</div>
          ) : (
            <div className="space-y-3">
              {detail.parts.map((part) => (
                <div key={part.id} className="border border-gray-100 rounded-2xl p-4 flex items-center justify-between gap-4">
                  <div>
                    <div className="font-semibold">Part {part.part_number}</div>
                    <div className="text-xs text-[#888888] mt-1">
                      {part.filename} • pages {part.page_start ?? '?'} - {part.page_end ?? '?'}
                    </div>
                  </div>
                  <a href={absoluteUrl(part.download_url)} className="px-3 py-2 rounded-lg bg-gray-100 hover:bg-gray-200 text-sm font-medium flex items-center gap-2">
                    <Download size={14} /> Download
                  </a>
                  <button
                    onClick={() => navigate(`/documents/${detail.id}/preview?partId=${part.id}`)}
                    className="px-3 py-2 rounded-lg bg-[#E8F0EB] hover:bg-[#dce9e0] text-sm font-medium"
                  >
                    Preview
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white rounded-3xl p-8 shadow-sm h-fit">
          <h2 className="text-xl font-bold mb-3">Merge Summary</h2>
          <p className="text-sm text-[#888888] mb-6">
            Merge all cleaned DOCX parts for the selected project into one master manuscript file.
          </p>

          <div className="space-y-2 text-sm mb-6">
            <div>Project: {selectedDocument?.filename || 'None'}</div>
            <div>Parts: {detail?.parts.length || 0}</div>
            <div>Status: {selectedDocument?.status || 'N/A'}</div>
            <div>Merge ready: {validation?.ok ? 'YES' : 'NO'}</div>
          </div>

          {selectedId && (
            <div className="mb-4">
              <DeleteProjectButton documentId={selectedId} label="Delete Project" onDeleted={refreshDocuments} />
            </div>
          )}

          <button
            onClick={handleMerge}
            disabled={!selectedId || merging || !detail?.parts.length || !validation?.ok}
            className="w-full bg-[#222222] text-white px-4 py-3 rounded-xl font-medium hover:bg-[#333] disabled:opacity-60 flex items-center justify-center gap-2"
          >
            <Combine size={18} /> {merging ? 'Merging...' : 'Merge DOCX Parts'}
          </button>

          {validation && !validation.ok && (
            <div className="mt-4 text-xs text-red-600 space-y-1">
              <div>Missing chunks: {validation.missing_chunks.join(', ') || 'none'}</div>
              <div>Missing parts: {validation.missing_parts.join(', ') || 'none'}</div>
            </div>
          )}

          {detail?.merged_docx_path && (
            <a
              href={absoluteUrl(`/api/v1/documents/${detail.id}/merged/download`)}
              className="mt-4 inline-flex items-center gap-2 text-sm text-[#6A8776] font-medium hover:underline"
            >
              <Download size={14} /> Download current merged DOCX
            </a>
          )}
        </div>
      </div>
    </main>
  );
}
