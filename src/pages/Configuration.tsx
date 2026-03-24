import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';

import BackendUnavailableNotice from '../components/BackendUnavailableNotice';
import Header from '../components/Header';
import { api, DocumentDetail, isBackendUnavailableError } from '../lib/api';

export default function Configuration() {
  const navigate = useNavigate();
  const { id } = useParams();
  const [document, setDocument] = useState<DocumentDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [documents, setDocuments] = useState<Array<{ id: string; filename: string }>>([]);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [config, setConfig] = useState({
    book_title: '',
    split_mode: 'pages',
    pages_per_docx: 200,
    start_page: 1,
    end_page: 10000,
    keep_page_markers: true,
    generate_appendix_reference: true,
  });

  useEffect(() => {
    if (!id) return;
    const load = async () => {
      try {
        const data = await api.getDocument(id);
        const allDocs = await api.listDocuments({ limit: 200, offset: 0 });
        setDocument(data);
        setBackendUnavailable(false);
        setDocuments(allDocs.items.filter((item) => item.id !== id).map((item) => ({ id: item.id, filename: item.filename })));
        setConfig({
          book_title: data.config?.book_title || data.filename.replace(/\.pdf$/i, ''),
          split_mode: data.config?.split_mode || 'pages',
          pages_per_docx: data.config?.pages_per_docx || 200,
          start_page: data.config?.start_page || 1,
          end_page: data.config?.end_page || Math.max(1, data.page_count || 1),
          keep_page_markers: data.config?.keep_page_markers ?? true,
          generate_appendix_reference: data.config?.generate_appendix_reference ?? true,
        });
      } catch (loadError) {
        if (isBackendUnavailableError(loadError)) {
          setBackendUnavailable(true);
          setError('Failed to load project configuration because the backend API is unavailable.');
        } else {
          console.error(loadError);
          setError('Failed to load project configuration.');
        }
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [id]);

  const handleSubmit = async () => {
    if (!id) return;
    setSaving(true);
    setError(null);
    try {
      const result = await api.processDocument(id, config);
      setBackendUnavailable(false);
      navigate(`/documents/${id}?jobId=${result.job_id}`);
    } catch (submitError) {
      if (isBackendUnavailableError(submitError)) {
        setBackendUnavailable(true);
        setError('Failed to start processing because the backend API is unavailable.');
      } else {
        console.error(submitError);
        setError('Failed to start processing.');
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <main className="flex-1 flex flex-col h-full overflow-hidden">
      <Header title="Pipeline Config" subtitle="Configure deterministic DOCX generation for this manuscript project." />

      <div className="flex-1 overflow-y-auto pb-6 px-6 md:px-0 md:pr-2">
        <div className="bg-white rounded-3xl p-8 shadow-sm max-w-4xl">
          {backendUnavailable && <div className="mb-6"><BackendUnavailableNotice apiBaseUrl={api.baseUrl} /></div>}

          {loading ? (
            <div className="text-sm text-[#888888]">Loading configuration...</div>
          ) : (
            <div className="space-y-6">
              {error && <div className="p-4 rounded-xl bg-red-50 border border-red-100 text-sm text-red-700">{error}</div>}

              <div>
                <h2 className="text-2xl font-bold mb-2">{document?.filename}</h2>
                <p className="text-sm text-[#888888]">{document?.page_count || 0} source pages detected.</p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <label className="block">
                  <span className="text-sm font-medium text-gray-700">Project title</span>
                  <input
                    value={config.book_title}
                    onChange={(event) => setConfig((prev) => ({ ...prev, book_title: event.target.value }))}
                    className="mt-2 w-full px-4 py-3 rounded-xl border border-gray-200"
                  />
                </label>

                <label className="block">
                  <span className="text-sm font-medium text-gray-700">Split strategy</span>
                  <select
                    value={config.split_mode}
                    onChange={(event) => setConfig((prev) => ({ ...prev, split_mode: event.target.value }))}
                    className="mt-2 w-full px-4 py-3 rounded-xl border border-gray-200 bg-white"
                  >
                    <option value="pages">Pages per DOCX</option>
                    <option value="hybrid">Hybrid</option>
                    <option value="chapters">Chapter-aware</option>
                  </select>
                </label>

                <label className="block">
                  <span className="text-sm font-medium text-gray-700">Pages per DOCX</span>
                  <input
                    type="number"
                    min={25}
                    max={1000}
                    value={config.pages_per_docx}
                    onChange={(event) => setConfig((prev) => ({ ...prev, pages_per_docx: Number(event.target.value) || 200 }))}
                    className="mt-2 w-full px-4 py-3 rounded-xl border border-gray-200"
                  />
                </label>

                <div className="grid grid-cols-2 gap-4">
                  <label className="block">
                    <span className="text-sm font-medium text-gray-700">Start page</span>
                    <input
                      type="number"
                      min={1}
                      value={config.start_page}
                      onChange={(event) => setConfig((prev) => ({ ...prev, start_page: Number(event.target.value) || 1 }))}
                      className="mt-2 w-full px-4 py-3 rounded-xl border border-gray-200"
                    />
                  </label>
                  <label className="block">
                    <span className="text-sm font-medium text-gray-700">End page</span>
                    <input
                      type="number"
                      min={config.start_page}
                      value={config.end_page}
                      onChange={(event) => setConfig((prev) => ({ ...prev, end_page: Number(event.target.value) || prev.end_page }))}
                      className="mt-2 w-full px-4 py-3 rounded-xl border border-gray-200"
                    />
                  </label>
                </div>
              </div>

              <div className="space-y-3">
                {documents.length > 0 && (
                  <div>
                    <span className="text-sm font-medium text-gray-700">Clone config from existing project</span>
                    <div className="mt-2 flex gap-3">
                      <select id="clone-source" className="flex-1 px-4 py-3 rounded-xl border border-gray-200 bg-white">
                        <option value="">Select project</option>
                        {documents.map((item) => (
                          <option key={item.id} value={item.id}>{item.filename}</option>
                        ))}
                      </select>
                      <button
                        onClick={async () => {
                          const select = document.getElementById('clone-source') as HTMLSelectElement | null;
                          const sourceId = select?.value;
                          if (!sourceId || !id) return;
                          try {
                            await api.cloneConfig(id, sourceId);
                            const data = await api.getDocument(id);
                            setDocument(data);
                            if (data.config) {
                              setConfig({
                                book_title: data.config.book_title,
                                split_mode: data.config.split_mode,
                                pages_per_docx: data.config.pages_per_docx,
                                start_page: data.config.start_page,
                                end_page: data.config.end_page,
                                keep_page_markers: data.config.keep_page_markers,
                                generate_appendix_reference: data.config.generate_appendix_reference,
                              });
                            }
                          } catch (cloneError) {
                            console.error(cloneError);
                            setError('Failed to clone configuration.');
                          }
                        }}
                        className="px-4 py-3 rounded-xl border border-gray-200 font-medium hover:bg-gray-50"
                      >
                        Clone
                      </button>
                    </div>
                  </div>
                )}

                <label className="flex items-center gap-3 text-sm text-gray-700">
                  <input
                    type="checkbox"
                    checked={config.keep_page_markers}
                    onChange={(event) => setConfig((prev) => ({ ...prev, keep_page_markers: event.target.checked }))}
                  />
                  Keep source page markers in generated parts
                </label>
                <label className="flex items-center gap-3 text-sm text-gray-700">
                  <input
                    type="checkbox"
                    checked={config.generate_appendix_reference}
                    onChange={(event) => setConfig((prev) => ({ ...prev, generate_appendix_reference: event.target.checked }))}
                  />
                  Reserve appendix/reference extraction for later merge phases
                </label>
              </div>

              {document?.latest_job?.status === 'IN_PROGRESS' && (
                <div className="p-4 rounded-xl bg-blue-50 border border-blue-100 text-sm text-blue-700 flex items-center justify-between">
                  <span>A processing job is already running for this document.</span>
                  <button
                    onClick={() => navigate(`/documents/${id}`)}
                    className="ml-4 underline font-medium hover:text-blue-900"
                  >
                    View Progress
                  </button>
                </div>
              )}

              <div className="flex justify-end gap-3 pt-4">
                <button
                  onClick={() => navigate(`/documents/${id}`)}
                  className="px-5 py-3 rounded-xl border border-gray-200 font-medium"
                >
                  Cancel
                </button>
                <button
                  onClick={handleSubmit}
                  disabled={saving || document?.latest_job?.status === 'IN_PROGRESS'}
                  className="px-5 py-3 rounded-xl bg-[#222222] text-white font-medium hover:bg-[#333] disabled:opacity-60"
                >
                  {saving ? 'Starting...' : document?.latest_job?.status === 'IN_PROGRESS' ? 'Already processing' : 'Start Processing'}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
