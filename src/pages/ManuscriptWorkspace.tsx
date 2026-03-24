import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  Columns2,
  AlignLeft,
  Loader2,
  BookText,
  ChevronRight,
  X,
  RotateCcw,
  Eye,
} from 'lucide-react';

import Header from '../components/Header';
import SectionCard from '../components/SectionCard';
import {
  api,
  draftApi,
  ManuscriptDraft,
  ManuscriptSection,
  SectionVersion,
} from '../lib/api';

const ASSEMBLE_MODES = [
  {
    key: 'raw_merge',
    label: 'Raw Merge',
    description: 'Concatenates all sections in order with minimal formatting. Best for quick review.',
  },
  {
    key: 'structured',
    label: 'Structured',
    description: 'Inserts chapter and page breaks where marked, with section headings styled.',
  },
  {
    key: 'publication_ready',
    label: 'Publication-Ready',
    description: 'Full typographic treatment: front matter, TOC, headers/footers, consistent spacing.',
  },
];

export default function ManuscriptWorkspace() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [document, setDocument] = useState<{ filename: string; status: string } | null>(null);
  const [draft, setDraft] = useState<ManuscriptDraft | null>(null);
  const [sections, setSections] = useState<ManuscriptSection[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [splitMode, setSplitMode] = useState(false);

  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyVersions, setHistoryVersions] = useState<SectionVersion[]>([]);
  const [historySectionId, setHistorySectionId] = useState<string | null>(null);
  const [historyRestoring, setHistoryRestoring] = useState<string | null>(null);

  const [assembleOpen, setAssembleOpen] = useState(false);
  const [assembleMode, setAssembleMode] = useState<string>('structured');
  const [assembling, setAssembling] = useState(false);
  const [assembleError, setAssembleError] = useState<string | null>(null);
  const [assembleSuccess, setAssembleSuccess] = useState(false);

  const sectionRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const load = useCallback(async () => {
    if (!id) return;
    localStorage.setItem('lastWorkspaceDocId', id);
    try {
      const [docData, draftData] = await Promise.all([
        api.getDocument(id),
        draftApi.getDraft(id),
      ]);
      setDocument({ filename: docData.filename, status: docData.status });
      setDraft(draftData);
      const sectionData = await draftApi.getSections(draftData.id);
      setSections(sectionData);
      setError(null);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load workspace');
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const scrollToSection = (sectionId: string) => {
    const el = window.document.getElementById(`section-${sectionId}`);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  const handleSectionUpdate = (updated: ManuscriptSection) => {
    setSections((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
  };

  const handleMove = async (sectionId: string, direction: 'up' | 'down') => {
    if (!draft) return;
    try {
      const updated =
        direction === 'up'
          ? await draftApi.moveSectionUp(draft.id, sectionId)
          : await draftApi.moveSectionDown(draft.id, sectionId);
      if (Array.isArray(updated)) {
        setSections(updated);
      }
    } catch {
    }
  };

  const openHistory = async (sectionId: string) => {
    setHistorySectionId(sectionId);
    setHistoryOpen(true);
    setHistoryLoading(true);
    setHistoryVersions([]);
    try {
      const versions = await draftApi.getSectionVersions(sectionId);
      setHistoryVersions(versions);
    } catch {
      setHistoryVersions([]);
    } finally {
      setHistoryLoading(false);
    }
  };

  const closeHistory = () => {
    setHistoryOpen(false);
    setHistorySectionId(null);
    setHistoryVersions([]);
  };

  const restoreVersion = async (version: SectionVersion) => {
    if (!historySectionId) return;
    setHistoryRestoring(version.id);
    try {
      const updated = await draftApi.updateSection(historySectionId, { content: version.content });
      handleSectionUpdate(updated);
      closeHistory();
    } catch {
    } finally {
      setHistoryRestoring(null);
    }
  };

  const handleAssemble = async () => {
    if (!id) return;
    setAssembling(true);
    setAssembleError(null);
    setAssembleSuccess(false);
    try {
      await draftApi.assembleDraft(id, assembleMode);
      setAssembleSuccess(true);
      setTimeout(() => {
        setAssembleOpen(false);
        setAssembleSuccess(false);
      }, 1500);
    } catch (err: unknown) {
      setAssembleError(err instanceof Error ? err.message : 'Assembly failed');
    } finally {
      setAssembling(false);
    }
  };

  if (loading) {
    return (
      <main className="flex-1 flex items-center justify-center text-sm text-[#888888] gap-2">
        <Loader2 size={16} className="animate-spin" /> Loading workspace…
      </main>
    );
  }

  if (error || !draft) {
    return (
      <main className="flex-1 flex flex-col items-center justify-center gap-4">
        <p className="text-sm text-red-600">{error || 'Draft not found.'}</p>
        <button
          onClick={() => navigate(`/documents/${id}`)}
          className="px-4 py-2 rounded-xl bg-[#222222] text-white text-sm"
        >
          Back to Document
        </button>
      </main>
    );
  }

  const approvedCount = sections.filter((s) => s.status === 'approved').length;

  return (
    <main className="flex-1 flex flex-col h-full overflow-hidden">
      <Header
        title={document?.filename || 'Manuscript Workspace'}
        subtitle="Inspect, edit, and approve manuscript sections before final export."
      />

      <div className="flex-1 flex overflow-hidden">
        <aside className="hidden lg:flex w-56 shrink-0 flex-col bg-white border-r border-gray-100 overflow-y-auto p-4 gap-2">
          <div className="text-xs font-semibold uppercase tracking-wide text-[#888888] mb-2">Sections</div>
          {sections.map((section, idx) => (
            <button
              key={section.id}
              onClick={() => scrollToSection(section.id)}
              className="text-left px-3 py-2 rounded-xl text-sm hover:bg-[#E8F0EB] transition-colors group flex items-center gap-2"
            >
              <BookText size={13} className="shrink-0 text-[#6A8776]" />
              <span className="truncate text-[#222222]">
                {section.heading || `Section ${idx + 1}`}
              </span>
              <ChevronRight size={12} className="shrink-0 text-[#aaa] group-hover:text-[#6A8776] ml-auto" />
            </button>
          ))}
        </aside>

        <div className="flex-1 flex flex-col overflow-hidden">
          <div className="bg-white border-b border-gray-100 px-4 py-3 flex items-center gap-3 flex-wrap shrink-0">
            <button
              onClick={() => navigate(`/documents/${id}`)}
              className="flex items-center gap-1.5 text-sm text-[#888888] hover:text-[#222222]"
            >
              <ArrowLeft size={15} /> Back
            </button>
            <div className="h-5 w-px bg-gray-200" />
            <div className="flex items-center gap-2 text-sm">
              <span className="text-[#888888]">Draft:</span>
              <span className="font-medium capitalize">{draft.status}</span>
              <span className="text-[#888888]">•</span>
              <span className="text-[#888888]">
                {approvedCount}/{sections.length} approved
              </span>
            </div>
            <div className="ml-auto flex items-center gap-2 flex-wrap">
              <button
                onClick={() => setSplitMode((v) => !v)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-sm font-medium transition-colors ${
                  splitMode
                    ? 'bg-[#222222] text-white'
                    : 'bg-gray-100 hover:bg-gray-200 text-[#222222]'
                }`}
              >
                {splitMode ? <AlignLeft size={15} /> : <Columns2 size={15} />}
                {splitMode ? 'Single View' : 'Split View'}
              </button>
              <button
                onClick={() => setAssembleOpen(true)}
                className="px-4 py-1.5 rounded-xl bg-[#6A8776] text-white text-sm font-medium hover:bg-[#5a7366]"
              >
                Assemble Draft
              </button>
              <button
                onClick={() => navigate(`/documents/${id}/preview`)}
                className="flex items-center gap-1.5 px-4 py-1.5 rounded-xl bg-[#222222] text-white text-sm font-medium hover:bg-[#333]"
              >
                <Eye size={14} /> Proceed to Preview
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto px-4 py-6 space-y-4">
            {sections.length === 0 && (
              <div className="text-sm text-[#888888] text-center py-16">
                No sections found in this draft.
              </div>
            )}
            {sections.map((section, idx) => (
              <SectionCard
                key={section.id}
                section={section}
                isFirst={idx === 0}
                isLast={idx === sections.length - 1}
                splitMode={splitMode}
                onUpdate={handleSectionUpdate}
                onMove={(dir) => handleMove(section.id, dir)}
                onOpenHistory={openHistory}
              />
            ))}
          </div>
        </div>
      </div>

      {historyOpen && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="absolute inset-0 bg-black/20" onClick={closeHistory} />
          <div className="relative w-full max-w-md bg-white shadow-xl flex flex-col h-full">
            <div className="flex items-center justify-between px-5 py-4 border-b border-gray-100">
              <h2 className="font-bold text-base">Version History</h2>
              <button onClick={closeHistory} className="p-1 rounded-lg hover:bg-gray-100">
                <X size={18} />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 space-y-3">
              {historyLoading && (
                <div className="flex items-center gap-2 text-sm text-[#888888]">
                  <Loader2 size={14} className="animate-spin" /> Loading…
                </div>
              )}
              {!historyLoading && historyVersions.length === 0 && (
                <div className="text-sm text-[#888888]">No version history available.</div>
              )}
              {historyVersions.map((version) => (
                <div
                  key={version.id}
                  className="border border-gray-100 rounded-2xl p-4 space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-xs text-[#888888]">
                      v{version.version_number} •{' '}
                      {new Date(version.created_at).toLocaleString()}
                      {version.is_original && (
                        <span className="ml-2 px-1.5 py-0.5 rounded bg-gray-100 text-gray-500 text-xs">
                          Original
                        </span>
                      )}
                    </div>
                    <button
                      onClick={() => restoreVersion(version)}
                      disabled={historyRestoring === version.id}
                      className="flex items-center gap-1 px-2 py-1 rounded-lg text-xs font-medium bg-[#E8F0EB] text-[#355846] hover:bg-[#dce9e0] disabled:opacity-50"
                    >
                      <RotateCcw size={11} />
                      {historyRestoring === version.id ? 'Restoring…' : 'Restore'}
                    </button>
                  </div>
                  <div className="text-sm text-[#444444] whitespace-pre-wrap line-clamp-4 bg-[#F8F8F8] rounded-xl p-2">
                    {version.content}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {assembleOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="absolute inset-0 bg-black/30" onClick={() => !assembling && setAssembleOpen(false)} />
          <div className="relative bg-white rounded-3xl shadow-xl w-full max-w-lg p-8 space-y-6">
            <div className="flex items-center justify-between">
              <h2 className="font-bold text-xl">Assemble Draft</h2>
              <button
                onClick={() => setAssembleOpen(false)}
                disabled={assembling}
                className="p-1.5 rounded-xl hover:bg-gray-100 disabled:opacity-50"
              >
                <X size={18} />
              </button>
            </div>
            <p className="text-sm text-[#888888]">
              Choose how the draft sections should be assembled into the final manuscript.
            </p>
            <div className="space-y-3">
              {ASSEMBLE_MODES.map((mode) => (
                <button
                  key={mode.key}
                  onClick={() => setAssembleMode(mode.key)}
                  className={`w-full text-left border rounded-2xl p-4 transition-colors ${
                    assembleMode === mode.key
                      ? 'border-[#6A8776] bg-[#F0F6F2]'
                      : 'border-gray-200 hover:border-gray-300'
                  }`}
                >
                  <div className="font-semibold text-sm mb-1">{mode.label}</div>
                  <div className="text-xs text-[#888888]">{mode.description}</div>
                </button>
              ))}
            </div>
            {assembleError && (
              <div className="text-sm text-red-600 bg-red-50 rounded-xl px-3 py-2">{assembleError}</div>
            )}
            {assembleSuccess && (
              <div className="text-sm text-green-700 bg-green-50 rounded-xl px-3 py-2">
                Draft assembled successfully!
              </div>
            )}
            <div className="flex gap-3 justify-end">
              <button
                onClick={() => setAssembleOpen(false)}
                disabled={assembling}
                className="px-4 py-2 rounded-xl border border-gray-200 text-sm font-medium disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={handleAssemble}
                disabled={assembling || assembleSuccess}
                className="px-5 py-2 rounded-xl bg-[#6A8776] text-white text-sm font-medium hover:bg-[#5a7366] disabled:opacity-50 flex items-center gap-2"
              >
                {assembling && <Loader2 size={14} className="animate-spin" />}
                {assembling ? 'Assembling…' : 'Confirm'}
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
