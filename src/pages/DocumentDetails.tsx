import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { BookOpen, CheckCircle, Download, FileText, Flag, Lock, Pencil, RefreshCw, Trash2 } from 'lucide-react';

import Header from '../components/Header';
import DeleteProjectButton from '../components/DeleteProjectButton';
import { absoluteUrl, api, ArtifactInfo, ChunkInfo, DocumentDetail, EventLog, ManuscriptSection, MergeValidation, ReviewStatus } from '../lib/api';

const ACTIVE_DOCUMENT_STATUSES = new Set(['QUEUED', 'PROCESSING']);
const ACTIVE_JOB_STATUSES = new Set(['PENDING', 'IN_PROGRESS']);

function ReviewStatusBadge({ status }: { status: ReviewStatus }) {
  const base = 'inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium';
  switch (status) {
    case 'PENDING':
      return <span className={`${base} bg-yellow-100 text-yellow-700`}>Awaiting</span>;
    case 'REVIEWED':
      return <span className={`${base} bg-orange-100 text-orange-700`}><Flag size={10} /> Flagged</span>;
    case 'APPROVED':
      return <span className={`${base} bg-green-100 text-green-700`}><CheckCircle size={10} /> Approved</span>;
    case 'LOCKED':
      return <span className={`${base} bg-gray-200 text-gray-700`}><Lock size={10} /> Locked</span>;
    default:
      return null;
  }
}

const phaseMap = [
  { key: 'queued', label: 'Queued' },
  { key: 'inspect', label: 'Inspect PDF' },
  { key: 'plan', label: 'Plan Chunks' },
  { key: 'extract', label: 'Extract Pages' },
  { key: 'clean_pass_1', label: 'Cleanup Pass 1' },
  { key: 'clean_pass_2', label: 'Cleanup Pass 2' },
  { key: 'final_normalize', label: 'Final Normalize' },
  { key: 'part_generate', label: 'Generate Parts' },
  { key: 'appendix_extract', label: 'Appendix Extract' },
  { key: 'merge_prep', label: 'Merge Prep' },
  { key: 'completed', label: 'Completed' },
];

function formatDate(value?: string) {
  if (!value) return 'Unknown';
  return new Date(value).toLocaleString();
}

export default function DocumentDetails() {
  const { id } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const [document, setDocument] = useState<DocumentDetail | null>(null);
  const [chunks, setChunks] = useState<ChunkInfo[]>([]);
  const [events, setEvents] = useState<EventLog[]>([]);
  const [artifacts, setArtifacts] = useState<ArtifactInfo[]>([]);
  const [mergeValidation, setMergeValidation] = useState<MergeValidation | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<'chunks' | 'artifacts' | 'logs' | 'config'>('chunks');
  const [previewLines, setPreviewLines] = useState<string[]>([]);
  const [previewTitle, setPreviewTitle] = useState('');
  const [previewQuery, setPreviewQuery] = useState('');
  const [selectedChunkIds, setSelectedChunkIds] = useState<string[]>([]);
  const [bulkStageKey, setBulkStageKey] = useState('extract');
  const [chunkSectionMap, setChunkSectionMap] = useState<Record<string, ManuscriptSection>>({});
  const previewRef = React.useRef<HTMLDivElement | null>(null);

  const searchParams = new URLSearchParams(location.search);
  const jobId = searchParams.get('jobId');

  const loadDocument = useCallback(async (documentId: string) => {
    const data = await api.getDocument(documentId);
    setDocument(data);
    setError(null);
    return data;
  }, []);

  const loadChunkTabData = useCallback(async (documentId: string) => {
    const [chunkData, mergeData, reviewData] = await Promise.all([
      api.getChunks(documentId),
      api.getMergeValidation(documentId),
      api.getDocumentReviewQueue(documentId).catch(() => null),
    ]);

    setChunks(chunkData);
    setMergeValidation(mergeData);

    const map: Record<string, ManuscriptSection> = {};
    if (reviewData?.sections) {
      for (const section of reviewData.sections) {
        if (section.chunk_id) {
          map[section.chunk_id] = section;
        }
      }
    }
    setChunkSectionMap(map);
  }, []);

  const loadArtifactsTabData = useCallback(async (documentId: string) => {
    const artifactData = await api.getArtifacts(documentId);
    setArtifacts(artifactData);
  }, []);

  const loadLogsTabData = useCallback(async (documentId: string) => {
    const eventData = await api.getEvents(documentId);
    setEvents(eventData);
  }, []);

  const loadTabData = useCallback(async (documentId: string, tab: 'chunks' | 'artifacts' | 'logs' | 'config') => {
    if (tab === 'chunks') {
      await loadChunkTabData(documentId);
      return;
    }
    if (tab === 'artifacts') {
      await loadArtifactsTabData(documentId);
      return;
    }
    if (tab === 'logs') {
      await loadLogsTabData(documentId);
      return;
    }
    if (!mergeValidation) {
      const mergeData = await api.getMergeValidation(documentId);
      setMergeValidation(mergeData);
    }
  }, [loadArtifactsTabData, loadChunkTabData, loadLogsTabData, mergeValidation]);

  useEffect(() => {
    if (!id) return;
    let active = true;

    const load = async () => {
      try {
        await loadDocument(id);
        await loadTabData(id, activeTab);
      } catch (loadError) {
        console.error(loadError);
        if (active) setError('Failed to load project details.');
      } finally {
        if (active) setLoading(false);
      }
    };

    load();
    return () => {
      active = false;
    };
  }, [activeTab, id, jobId, loadDocument, loadTabData]);

  const shouldPoll = useMemo(() => {
    const documentStatus = (document?.status || '').toUpperCase();
    const jobStatus = (document?.latest_job?.status || '').toUpperCase();
    return ACTIVE_DOCUMENT_STATUSES.has(documentStatus) || ACTIVE_JOB_STATUSES.has(jobStatus);
  }, [document]);

  useEffect(() => {
    if (!id || !shouldPoll) return;

    const interval = window.setInterval(async () => {
      if (window.document.visibilityState !== 'visible') return;

      try {
        await loadDocument(id);
        await loadTabData(id, activeTab);
      } catch (loadError) {
        console.error(loadError);
      }
    }, 8000);

    return () => window.clearInterval(interval);
  }, [activeTab, id, loadDocument, loadTabData, shouldPoll]);

  const phases = useMemo(() => {
    const current = document?.latest_job?.stage_key || 'queued';
    return phaseMap.map((phase, index) => {
      const currentIndex = phaseMap.findIndex((item) => item.key === current);
      return {
        ...phase,
        state: currentIndex > index ? 'done' : currentIndex === index ? 'active' : 'pending',
      };
    });
  }, [document]);

  const loadPartPreview = async (partId: string, title: string) => {
    try {
      const response = await fetch(`${api.baseUrl}/api/v1/documents/parts/${partId}/preview?q=${encodeURIComponent(previewQuery)}`);
      const data = await response.json();
      setPreviewTitle(title);
      setPreviewLines(data.lines || []);
      setTimeout(() => previewRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 0);
    } catch (err) {
      console.error(err);
      setPreviewTitle(title);
      setPreviewLines(['Preview unavailable']);
    }
  };

  const loadArtifactPreview = async (artifactId: string, title: string) => {
    try {
      const response = await fetch(`${api.baseUrl}/api/v1/documents/artifacts/${artifactId}/preview?q=${encodeURIComponent(previewQuery)}`);
      const data = await response.json();
      setPreviewTitle(title);
      setPreviewLines(data.lines || []);
      setTimeout(() => previewRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 0);
    } catch (err) {
      console.error(err);
      setPreviewTitle(title);
      setPreviewLines(['Preview unavailable']);
    }
  };

  if (loading) {
    return <main className="flex-1 flex items-center justify-center text-sm text-[#888888]">Loading project...</main>;
  }

  if (error || !document) {
    return (
      <main className="flex-1 flex flex-col items-center justify-center gap-4">
        <p className="text-sm text-red-600">{error || 'Project not found.'}</p>
        <button onClick={() => navigate('/documents')} className="px-4 py-2 rounded-lg bg-[#222222] text-white">
          Back to Projects
        </button>
      </main>
    );
  }

  return (
    <main className="flex-1 flex flex-col h-full overflow-hidden">
      <Header title={document.filename} subtitle="Project dashboard, pipeline progress, manifests, and generated manuscript parts." />

      <div className="flex-1 overflow-y-auto pb-6 px-6 md:px-0 md:pr-2 space-y-6">
        <div className="bg-white rounded-3xl p-8 shadow-sm">
          <div className="flex flex-col lg:flex-row justify-between gap-6">
            <div>
              <div className="text-xs uppercase tracking-wide text-[#888888] mb-2">Project status</div>
              <div className="text-3xl font-bold mb-2">{document.status}</div>
              <div className="text-sm text-[#888888]">
                {document.page_count} pages • {document.part_count} parts • updated {formatDate(document.updated_at)}
              </div>
              {document.latest_job?.progress_message && (
                <div className="mt-3 text-sm text-[#6A8776]">{document.latest_job.progress_message}</div>
              )}
              {document.latest_job && (
                <div className="mt-3 inline-flex items-center gap-2 rounded-full bg-[#E8F0EB] px-3 py-1 text-xs font-medium text-[#355846]">
                  <span>{document.latest_job.stage_name}</span>
                  <span>•</span>
                  <span>{Math.round(document.latest_job.progress_percent)}%</span>
                  <span>•</span>
                  <span>{document.latest_job.status}</span>
                </div>
              )}
            </div>

            <div className="flex flex-wrap items-start gap-2 self-start">
              {document.status === 'completed' && (
                <button
                  onClick={() => {
                    localStorage.setItem('lastWorkspaceDocId', document.id);
                    navigate(`/workspace/${document.id}`);
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#6A8776] text-white text-sm font-medium hover:bg-[#5a7666]"
                >
                  <BookOpen size={14} /> Open Workspace
                </button>
              )}
              {document.merged_docx_available && (
                <a
                  href={absoluteUrl(`/api/v1/documents/${document.id}/merged/download`)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#6A8776] text-white text-sm font-medium hover:bg-[#5a7666]"
                >
                  <Download size={14} /> Merged DOCX
                </a>
              )}
              <a
                href={absoluteUrl(`/api/v1/documents/${document.id}/source`)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 text-sm font-medium hover:bg-gray-50"
              >
                <Download size={14} /> Source PDF
              </a>
              <button
                onClick={() => navigate(`/config/${document.id}`)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-200 text-sm font-medium hover:bg-gray-50"
              >
                <Pencil size={14} /> Edit Config
              </button>
              <DeleteProjectButton
                documentId={document.id}
                label="Delete"
                onDeleted={() => navigate('/documents')}
                className="!px-3 !py-1.5 !text-sm !rounded-lg"
              />
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-[1fr_1.2fr] gap-6">
          <div className="bg-white rounded-3xl p-8 shadow-sm">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-xl font-bold">Pipeline Phases</h2>
              <button onClick={() => window.location.reload()} className="text-sm text-[#6A8776] flex items-center gap-2">
                <RefreshCw size={14} /> Refresh
              </button>
            </div>
            <div className="space-y-4">
              {phases.map((phase) => (
                <div key={phase.key} className="flex items-center gap-3">
                  <div className={`w-3 h-3 rounded-full ${phase.state === 'done' ? 'bg-[#6A8776]' : phase.state === 'active' ? 'bg-blue-500' : 'bg-gray-300'}`} />
                  <div className="font-medium text-sm flex-1">{phase.label}</div>
                  {phase.state === 'active' && document.latest_job && (
                    <div className="w-40 h-2 bg-gray-100 rounded-full overflow-hidden">
                      <div className="h-full bg-[#6A8776]" style={{ width: `${Math.max(8, Math.round(document.latest_job.progress_percent))}%` }} />
                    </div>
                  )}
                </div>
              ))}
            </div>

            {document.manifest_summary && (
              <div className="mt-8 pt-6 border-t border-gray-100 space-y-2 text-sm">
                <div className="font-semibold">Manifest summary</div>
                <div>Range: {document.manifest_summary.start_page} - {document.manifest_summary.end_page}</div>
                <div>Kept pages: {document.manifest_summary.kept_pages}</div>
                <div>Dropped pages: {document.manifest_summary.dropped_pages}</div>
                <div>Pages per DOCX: {document.manifest_summary.pages_per_docx}</div>
              </div>
            )}
          </div>

          <div className="bg-white rounded-3xl p-8 shadow-sm">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-xl font-bold">Generated Parts</h2>
              <button
                onClick={() => navigate(`/assembly/${document.id}`)}
                className="text-sm font-medium text-[#6A8776] hover:underline"
              >
                Open Assembly
              </button>
            </div>

            {document.parts.length === 0 ? (
              <div className="text-sm text-[#888888]">Parts will appear here after DOCX generation finishes.</div>
            ) : (
              <div className="space-y-3">
                {document.parts.map((part) => (
                  <div key={part.id} className="border border-gray-100 rounded-2xl p-4 flex items-center justify-between gap-4">
                    <div className="min-w-0">
                      <div className="font-semibold truncate">{part.filename}</div>
                      <div className="text-xs text-[#888888] mt-1">
                        Part {part.part_number} • pages {part.page_start ?? '?'} - {part.page_end ?? '?'} • {part.page_count ?? 0} kept pages
                      </div>
                    </div>
                    <a href={absoluteUrl(part.download_url)} className="shrink-0 px-3 py-2 rounded-lg bg-gray-100 hover:bg-gray-200 text-sm font-medium flex items-center gap-2">
                      <Download size={14} /> Download
                    </a>
                    <button onClick={() => navigate(`/documents/${document.id}/preview?partId=${part.id}`)} className="shrink-0 px-3 py-2 rounded-lg bg-[#E8F0EB] hover:bg-[#dce9e0] text-sm font-medium">
                      Preview
                    </button>
                  </div>
                ))}
              </div>
            )}

            {document.manifest_available && (
              <div className="mt-6 pt-6 border-t border-gray-100">
                <a href={absoluteUrl(`/api/v1/documents/${document.id}/manifest`)} className="text-sm text-[#6A8776] font-medium hover:underline">
                  Open manifest JSON
                </a>
              </div>
            )}
          </div>
        </div>

        <div className="bg-white rounded-3xl p-8 shadow-sm">
          <div className="flex flex-wrap gap-3 mb-6">
            {[
              ['chunks', 'Chunks'],
              ['artifacts', 'Artifacts'],
              ['logs', 'Logs'],
              ['config', 'Config'],
            ].map(([key, label]) => (
              <button
                key={key}
                onClick={() => setActiveTab(key as typeof activeTab)}
                className={`px-4 py-2 rounded-xl text-sm font-medium ${activeTab === key ? 'bg-[#222222] text-white' : 'bg-gray-100 text-[#222222]'}`}
              >
                {label}
              </button>
            ))}
          </div>

          {activeTab === 'chunks' && (
            <div className="space-y-3">
              <div className="text-sm text-[#888888] mb-3">
                Merge validation: {mergeValidation?.ok ? 'ready' : 'blocked'}
              </div>
              <div className="mb-4 flex gap-3">
                <select
                  className="px-3 py-2 rounded-xl border border-gray-200 bg-white text-sm"
                  value={bulkStageKey}
                  onChange={(e) => setBulkStageKey(e.target.value)}
                >
                  <option value="extract">From Extract</option>
                  <option value="clean_pass_1">From Cleanup</option>
                  <option value="part_generate">From Part Generate</option>
                </select>
                <button
                  onClick={async () => {
                    if (!document || selectedChunkIds.length === 0) return;
                    try {
                      await api.rerunChunks(document.id, selectedChunkIds, bulkStageKey);
                      await Promise.all([
                        loadDocument(document.id),
                        loadChunkTabData(document.id),
                      ]);
                    } catch (error) {
                      console.error(error);
                      window.alert('Failed to rerun selected chunks.');
                    }
                  }}
                  disabled={selectedChunkIds.length === 0}
                  className="px-4 py-2 rounded-xl bg-[#222222] text-white text-sm font-medium disabled:opacity-50"
                >
                  Rerun Selected Chunks
                </button>
              </div>
              {chunks.map((chunk) => {
                const section = chunkSectionMap[chunk.id];
                return (
                <div key={chunk.id} className="border border-gray-100 rounded-2xl p-4">
                  <div className="flex justify-between gap-4">
                    <div className="flex items-start gap-3">
                      <input
                        type="checkbox"
                        checked={selectedChunkIds.includes(chunk.id)}
                        onChange={(event) => {
                          setSelectedChunkIds((current) =>
                            event.target.checked ? [...current, chunk.id] : current.filter((id) => id !== chunk.id)
                          );
                        }}
                        className="mt-1"
                      />
                      <div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-semibold">Chunk {chunk.chunk_index}</span>
                        {section && <ReviewStatusBadge status={section.review_status} />}
                      </div>
                      <div className="text-xs text-[#888888] mt-1">
                        Pages {chunk.page_start}-{chunk.page_end} • {chunk.page_count} pages • retries {chunk.retry_count}
                        {chunk.chapter_title && (
                          <span className="ml-2 text-[#6A8776] font-medium">— {chunk.chapter_title}</span>
                        )}
                      </div>
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="text-sm font-medium">{chunk.status}</div>
                      {section && (
                        <button
                          onClick={() => navigate(`/workspace/${document.id}?sectionId=${section.id}`)}
                          className="px-3 py-1 rounded-lg bg-[#E8F0EB] hover:bg-[#dce9e0] text-xs font-medium text-[#355846]"
                        >
                          Review
                        </button>
                      )}
                      <button
                        onClick={async () => {
                          if (!document) return;
                          try {
                            await api.rerunChunk(document.id, chunk.id);
                            await Promise.all([
                              loadDocument(document.id),
                              loadChunkTabData(document.id),
                            ]);
                          } catch (error) {
                            console.error(error);
                            window.alert('Failed to rerun chunk.');
                          }
                        }}
                        className="px-3 py-1 rounded-lg bg-gray-100 hover:bg-gray-200 text-xs font-medium"
                      >
                        Rerun
                      </button>
                    </div>
                  </div>
                  <div className="text-xs text-[#6A8776] mt-3">Stage: {chunk.current_stage} • {Math.round(chunk.progress_percent)}%</div>
                  {chunk.error_log && <div className="mt-2 text-xs text-red-600">{chunk.error_log}</div>}
                </div>
                );
              })}
            </div>
          )}

          {activeTab === 'artifacts' && (
            <div className="space-y-3">
              {artifacts.map((artifact) => (
                <div key={artifact.id} className="border border-gray-100 rounded-2xl p-4 flex items-center justify-between gap-4">
                  <div>
                    <div className="font-semibold">{artifact.label}</div>
                    <div className="text-xs text-[#888888] mt-1">{artifact.type} • {artifact.path}</div>
                  </div>
                  <div className="flex gap-2">
                    <a href={absoluteUrl(`/api/v1/documents/artifacts/${artifact.id}/download`)} className="px-3 py-2 rounded-lg bg-gray-100 hover:bg-gray-200 text-sm font-medium">
                      Download
                    </a>
                    <button onClick={() => loadArtifactPreview(artifact.id, artifact.label)} className="px-3 py-2 rounded-lg bg-[#E8F0EB] hover:bg-[#dce9e0] text-sm font-medium">
                      Preview
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {activeTab === 'logs' && (
            <div className="space-y-3 max-h-[520px] overflow-y-auto">
              {events.map((event) => (
                <div key={event.id} className="border border-gray-100 rounded-2xl p-4">
                  <div className="text-xs text-[#888888]">{formatDate(event.created_at)} • {event.level} • {event.stage_key || 'system'}</div>
                  <div className="mt-2 text-sm">{event.message}</div>
                </div>
              ))}
            </div>
          )}

          {activeTab === 'config' && (
            <div className="text-sm space-y-2">
              <div>Title: {document.config?.book_title}</div>
              <div>Split mode: {document.config?.split_mode}</div>
              <div>Pages per DOCX: {document.config?.pages_per_docx}</div>
              <div>Keep page markers: {String(document.config?.keep_page_markers)}</div>
              <div>Appendix extraction: {String(document.config?.generate_appendix_reference)}</div>
              {mergeValidation && (
                <div className="pt-4 border-t border-gray-100 mt-4">
                  <div className="font-semibold mb-2">Pre-merge validation</div>
                  <div>OK: {String(mergeValidation.ok)}</div>
                  <div>Missing chunks: {mergeValidation.missing_chunks.join(', ') || 'none'}</div>
                  <div>Missing parts: {mergeValidation.missing_parts.join(', ') || 'none'}</div>
                </div>
              )}
              {document.latest_job && (
                <div className="pt-4 border-t border-gray-100 mt-4 flex gap-3">
                  <button
                    onClick={async () => {
                      try {
                        await api.cancelJob(document.latest_job!.job_id);
                        const data = await api.getDocument(document.id);
                        setDocument(data);
                      } catch (error) {
                        console.error(error);
                        window.alert('Failed to cancel job.');
                      }
                    }}
                    className="px-4 py-2 rounded-xl border border-red-200 text-red-600 text-sm font-medium hover:bg-red-50"
                  >
                    Cancel Job
                  </button>
                  <button
                    onClick={async () => {
                      try {
                        await api.archiveDocument(document.id);
                        const data = await api.getDocument(document.id);
                        setDocument(data);
                      } catch (error) {
                        console.error(error);
                        window.alert('Failed to archive project.');
                      }
                    }}
                    className="px-4 py-2 rounded-xl border border-gray-200 text-sm font-medium hover:bg-gray-50"
                  >
                    Archive Project
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        <div ref={previewRef} className="bg-white rounded-3xl p-8 shadow-sm">
          <div className="flex items-center justify-between gap-4 mb-4">
            <h2 className="text-xl font-bold">Preview & Search</h2>
            <input
              value={previewQuery}
              onChange={(event) => setPreviewQuery(event.target.value)}
              placeholder="Filter preview text..."
              className="px-4 py-2 rounded-xl border border-gray-200 w-full max-w-sm"
            />
          </div>
          <div className="text-sm font-medium mb-3">{previewTitle || 'Select a part or artifact preview'}</div>
          <div className="max-h-[360px] overflow-y-auto rounded-2xl bg-[#F8F8F8] p-4 text-sm whitespace-pre-wrap">
            {previewLines.length ? previewLines.join('\n') : 'No preview loaded.'}
          </div>
        </div>
      </div>
    </main>
  );
}
