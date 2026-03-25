import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Clock3, FileText, FolderKanban, Layers3, Upload } from 'lucide-react';

import Header from '../components/Header';
import BackendUnavailableNotice from '../components/BackendUnavailableNotice';
import DeleteProjectButton from '../components/DeleteProjectButton';
import { api, DocumentSummary, isBackendUnavailableError } from '../lib/api';
import { useAuth } from '../contexts/AuthContext';

const ACTIVE_DOCUMENT_STATUSES = new Set(['QUEUED', 'PROCESSING']);

function formatDate(value: string) {
  return new Date(value).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export default function Dashboard() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [systemHealth, setSystemHealth] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [backendUnavailable, setBackendUnavailable] = useState(false);
  const [healthLoaded, setHealthLoaded] = useState(false);

  const hasActiveJobs = useMemo(
    () => documents.some((item) => ACTIVE_DOCUMENT_STATUSES.has((item.status || '').toUpperCase())),
    [documents],
  );

  useEffect(() => {
    let active = true;

    const load = async () => {
      try {
        const [data, health] = await Promise.all([
          api.listDocuments(),
          healthLoaded ? Promise.resolve(systemHealth) : api.getSystemHealth(),
        ]);
        if (active) {
          setDocuments(data.items);
          if (!healthLoaded) {
            setSystemHealth(health);
            setHealthLoaded(true);
          }
          setBackendUnavailable(false);
        }
      } catch (error) {
        if (active && isBackendUnavailableError(error)) {
          setBackendUnavailable(true);
          setDocuments([]);
          setSystemHealth({});
          setHealthLoaded(false);
        } else {
          console.error('Failed to load dashboard documents', error);
        }
      } finally {
        if (active) setLoading(false);
      }
    };

    load();
    return () => {
      active = false;
    };
  }, [backendUnavailable, healthLoaded]);

  useEffect(() => {
    if (backendUnavailable || !hasActiveJobs) return;

    const interval = window.setInterval(() => {
      if (document.visibilityState !== 'visible') return;
      api.listDocuments()
        .then((data) => {
          setDocuments(data.items);
          setBackendUnavailable(false);
        })
        .catch((error) => {
          if (isBackendUnavailableError(error)) {
            setBackendUnavailable(true);
            setDocuments([]);
          } else {
            console.error('Failed to refresh documents', error);
          }
        });
    }, 10000);

    return () => window.clearInterval(interval);
  }, [backendUnavailable, hasActiveJobs]);

  const refreshDocuments = async () => {
    try {
      const data = await api.listDocuments();
      setDocuments(data.items);
      setBackendUnavailable(false);
    } catch (error) {
      if (isBackendUnavailableError(error)) {
        setBackendUnavailable(true);
        setDocuments([]);
        return;
      }
      console.error('Failed to refresh documents', error);
    }
  };

  const stats = useMemo(() => {
    const queued = documents.filter((item) => ['UPLOADED', 'QUEUED'].includes(item.status)).length;
    const processing = documents.filter((item) => item.status === 'PROCESSING').length;
    const ready = documents.filter((item) => item.status === 'READY').length;
    return { queued, processing, ready, total: documents.length };
  }, [documents]);

  const recent = documents.slice(0, 6);

  return (
    <main className="flex-1 flex flex-col h-full overflow-hidden">
      <Header
        title={`Hello, ${user?.displayName?.split(' ')[0] || 'there'}`}
        subtitle="Monitor manuscript projects, processing jobs, and merge-ready outputs."
      />

      <div className="flex-1 overflow-y-auto pb-6 px-6 md:px-0 md:pr-2">
        {backendUnavailable && <div className="mb-6"><BackendUnavailableNotice apiBaseUrl={api.baseUrl} /></div>}

        <div className="grid grid-cols-1 xl:grid-cols-4 gap-6 mb-6">
          {[
            { label: 'Projects', value: stats.total, icon: FolderKanban },
            { label: 'Queued', value: stats.queued, icon: Clock3 },
            { label: 'Processing', value: stats.processing, icon: Layers3 },
            { label: 'Ready Outputs', value: stats.ready, icon: FileText },
          ].map((card) => (
            <div key={card.label} className="bg-white rounded-3xl p-6 shadow-sm">
              <div className="w-12 h-12 rounded-2xl bg-[#E8F0EB] text-[#6A8776] flex items-center justify-center mb-4">
                <card.icon size={22} />
              </div>
              <div className="text-3xl font-bold text-[#222222]">{card.value}</div>
              <div className="text-sm text-[#888888] mt-1">{card.label}</div>
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-6">
          <div className="bg-white rounded-3xl p-6 shadow-sm">
            <div className="text-sm text-[#888888]">Storage Usage</div>
            <div className="text-2xl font-bold mt-2">{(((systemHealth.storage_bytes || 0) / 1024) / 1024).toFixed(1)} MB</div>
          </div>
          <div className="bg-white rounded-3xl p-6 shadow-sm">
            <div className="text-sm text-[#888888]">Chunks</div>
            <div className="text-2xl font-bold mt-2">{systemHealth.chunk_count || 0}</div>
          </div>
          <div className="bg-white rounded-3xl p-6 shadow-sm">
            <div className="text-sm text-[#888888]">Failed Projects</div>
            <div className="text-2xl font-bold mt-2">{systemHealth.failed_count || 0}</div>
          </div>
          <div className="bg-white rounded-3xl p-6 shadow-sm">
            <div className="text-sm text-[#888888]">Failed Chunks</div>
            <div className="text-2xl font-bold mt-2">{systemHealth.failed_chunks || 0}</div>
          </div>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-[1.2fr_2fr] gap-6">
          <div className="bg-white rounded-3xl p-8 shadow-sm flex flex-col justify-between min-h-[280px]">
            <div>
              <div className="w-14 h-14 rounded-2xl bg-[#222222] text-white flex items-center justify-center mb-5">
                <Upload size={24} />
              </div>
              <h2 className="text-2xl font-bold mb-2">New Manuscript Project</h2>
              <p className="text-sm text-[#888888] leading-relaxed">
                Upload a very large PDF, configure chunk sizing, and start the strict preservation pipeline from the web UI.
              </p>
            </div>
            <button
              onClick={() => navigate('/upload')}
              className="mt-8 bg-[#222222] text-white px-5 py-3 rounded-xl font-medium hover:bg-[#333] transition-colors"
            >
              Upload PDF
            </button>
          </div>

          <div className="bg-white rounded-3xl p-8 shadow-sm min-h-[280px]">
            <div className="flex items-center justify-between mb-6">
              <div>
                <h2 className="text-2xl font-bold">Recent Projects</h2>
                <p className="text-sm text-[#888888]">Latest uploads, active jobs, and merge-ready runs.</p>
              </div>
              <button
                onClick={() => navigate('/documents')}
                className="text-sm font-medium text-[#6A8776] hover:underline"
              >
                View all
              </button>
            </div>

            {loading ? (
              <div className="text-sm text-[#888888]">Loading projects...</div>
            ) : recent.length === 0 ? (
              <div className="text-sm text-[#888888]">No projects yet.</div>
            ) : (
              <div className="space-y-3">
                {recent.map((item) => (
                  <div
                    key={item.id}
                    onClick={() => navigate(`/documents/${item.id}`)}
                    className="w-full text-left p-4 rounded-2xl border border-gray-100 hover:border-[#6A8776]/30 hover:bg-[#F8FBF9] transition-colors cursor-pointer"
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="min-w-0">
                        <div className="font-semibold truncate">{item.filename}</div>
                        <div className="text-xs text-[#888888] mt-1">
                          {item.page_count || 0} pages • {item.part_count} parts • {formatDate(item.updated_at)}
                        </div>
                      </div>
                      <div className="text-xs font-medium px-3 py-1 rounded-full bg-gray-100 text-[#222222] shrink-0">
                        {item.status}
                      </div>
                    </div>
                    {item.latest_job && (
                      <div className="mt-3 text-xs text-[#6A8776]">
                        {item.latest_job.stage_name} • {Math.round(item.latest_job.progress_percent)}%
                      </div>
                    )}
                    <div className="mt-4">
                      <DeleteProjectButton documentId={item.id} onDeleted={refreshDocuments} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </main>
  );
}
