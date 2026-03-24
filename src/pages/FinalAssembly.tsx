import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowUp,
  ArrowDown,
  CheckCircle2,
  ChevronRight,
  Download,
  Eye,
  FileText,
  Loader2,
  Settings,
  ToggleLeft,
  ToggleRight,
  X,
} from 'lucide-react';
import Header from '../components/Header';
import { api, draftApi, ManuscriptDraft, ManuscriptSection } from '../lib/api';

const ASSEMBLE_MODES = [
  {
    key: 'raw_merge',
    label: 'Raw Merge',
    description: 'Concatenates all sections with minimal formatting.',
  },
  {
    key: 'structured',
    label: 'Structured',
    description: 'Chapter breaks and section headings styled.',
  },
  {
    key: 'publication_ready',
    label: 'Publication-Ready',
    description: 'Full typographic treatment with front matter and TOC.',
  },
];

export default function FinalAssembly() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [document, setDocument] = useState<{ filename: string } | null>(null);
  const [draft, setDraft] = useState<ManuscriptDraft | null>(null);
  const [sections, setSections] = useState<ManuscriptSection[]>([]);
  const [excluded, setExcluded] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [assembleMode, setAssembleMode] = useState('structured');
  const [assembling, setAssembling] = useState(false);
  const [assembleError, setAssembleError] = useState<string | null>(null);
  const [assembleSuccess, setAssembleSuccess] = useState(false);
  const [modeOpen, setModeOpen] = useState(false);

  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);
  const [downloadUrl, setDownloadUrl] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!id) return;
    try {
      const [docData, draftData] = await Promise.all([
        api.getDocument(id),
        draftApi.getDraft(id),
      ]);
      setDocument({ filename: docData.filename });
      setDraft(draftData);
      const sectionData = await draftApi.getSections(draftData.id);
      setSections(sectionData);
    } catch (err: unknown) {
      let msg = err instanceof Error ? err.message : 'Failed to load assembly';
      try { const parsed = JSON.parse(msg); if (parsed.detail) msg = parsed.detail; } catch {}
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const moveUp = (idx: number) => {
    if (idx === 0) return;
    setSections((prev) => {
      const next = [...prev];
      [next[idx - 1], next[idx]] = [next[idx], next[idx - 1]];
      return next;
    });
  };

  const moveDown = (idx: number) => {
    setSections((prev) => {
      if (idx >= prev.length - 1) return prev;
      const next = [...prev];
      [next[idx], next[idx + 1]] = [next[idx + 1], next[idx]];
      return next;
    });
  };

  const toggleExclude = (sectionId: string) => {
    setExcluded((prev) => {
      const next = new Set(prev);
      if (next.has(sectionId)) {
        next.delete(sectionId);
      } else {
        next.add(sectionId);
      }
      return next;
    });
  };

  const toggleAppendix = () => {
    const appendixIds = sections
      .filter((s) => s.section_type === 'appendix' || s.section_type === 'back_matter')
      .map((s) => s.id);
    if (appendixIds.length === 0) return;
    const allExcluded = appendixIds.every((sid) => excluded.has(sid));
    setExcluded((prev) => {
      const next = new Set(prev);
      if (allExcluded) {
        appendixIds.forEach((sid) => next.delete(sid));
      } else {
        appendixIds.forEach((sid) => next.add(sid));
      }
      return next;
    });
  };

  const handleAssemble = async () => {
    if (!id) return;
    setAssembling(true);
    setAssembleError(null);
    setAssembleSuccess(false);
    try {
      await draftApi.assembleDraft(id, assembleMode);
      setAssembleSuccess(true);
      await load();
      setTimeout(() => setAssembleSuccess(false), 2000);
    } catch (err: unknown) {
      setAssembleError(err instanceof Error ? err.message : 'Assembly failed');
    } finally {
      setAssembling(false);
    }
  };

  const handleSaveOrder = async () => {
    if (!id) return;
    const orderedIds = sections
      .filter((s) => !excluded.has(s.id))
      .map((s) => s.id);
    try {
      await draftApi.reorderSections(id, orderedIds);
    } catch {
    }
  };

  const handleExport = async () => {
    if (!id) return;
    setExporting(true);
    setExportError(null);
    setDownloadUrl(null);
    try {
      const orderedIds = sections
        .filter((s) => !excluded.has(s.id))
        .map((s) => s.id);
      const response = await draftApi.exportDocx(id, orderedIds);
      if (!response.ok) {
        const text = await response.text();
        throw new Error(text || `Export failed: ${response.status}`);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      setDownloadUrl(url);
    } catch (err: unknown) {
      setExportError(err instanceof Error ? err.message : 'Export failed');
    } finally {
      setExporting(false);
    }
  };

  if (loading) {
    return (
      <main className="flex-1 flex items-center justify-center text-sm text-[#888888] gap-2">
        <Loader2 size={16} className="animate-spin" /> Loading assembly…
      </main>
    );
  }

  if (error || !draft) {
    return (
      <main className="flex-1 flex flex-col items-center justify-center gap-4">
        <p className="text-sm text-red-600">{error || 'Draft not found.'}</p>
        <button
          onClick={() => navigate(`/workspace/${id}`)}
          className="px-4 py-2 rounded-xl bg-[#222222] text-white text-sm"
        >
          Back to Workspace
        </button>
      </main>
    );
  }

  const appendixSections = sections.filter(
    (s) => s.section_type === 'appendix' || s.section_type === 'back_matter'
  );
  const appendixAllExcluded =
    appendixSections.length > 0 && appendixSections.every((s) => excluded.has(s.id));

  const activeSectionCount = sections.filter((s) => !excluded.has(s.id)).length;

  return (
    <main className="flex-1 flex flex-col h-full overflow-hidden">
      <Header
        title={document?.filename || 'Final Assembly'}
        subtitle="Order sections, include/exclude parts, and generate your final manuscript."
      />

      <div className="bg-white border-b border-gray-100 px-4 py-3 flex items-center gap-3 flex-wrap shrink-0">
        <button
          onClick={() => navigate(`/workspace/${id}`)}
          className="flex items-center gap-1.5 text-sm text-[#888888] hover:text-[#222222]"
        >
          <ArrowLeft size={15} /> Workspace
        </button>
        <div className="h-5 w-px bg-gray-200" />
        <span className="text-sm text-[#888888]">
          {activeSectionCount} of {sections.length} sections included
        </span>
        <div className="ml-auto flex items-center gap-2">
          <button
            onClick={() => navigate(`/workspace/${id}/book-preview`)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-gray-100 hover:bg-gray-200 text-sm font-medium"
          >
            <Eye size={14} /> Preview
          </button>
          <button
            onClick={() => navigate(`/publishing/${id}`)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-gray-100 hover:bg-gray-200 text-sm font-medium"
          >
            <Settings size={14} /> Publishing Tools
          </button>
        </div>
      </div>

      <div className="flex-1 flex overflow-hidden">
        <div className="flex-1 overflow-y-auto px-4 py-6 space-y-3">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-base">Section Order</h2>
            {appendixSections.length > 0 && (
              <button
                onClick={toggleAppendix}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-sm border border-gray-200 hover:border-gray-300 transition-colors"
              >
                {appendixAllExcluded ? (
                  <ToggleLeft size={14} className="text-[#888888]" />
                ) : (
                  <ToggleRight size={14} className="text-[#6A8776]" />
                )}
                {appendixAllExcluded ? 'Include' : 'Exclude'} Appendix
              </button>
            )}
          </div>

          {sections.length === 0 && (
            <div className="text-sm text-[#888888] text-center py-16">
              No sections found. Go back to the workspace and assemble a draft first.
            </div>
          )}

          {sections.map((section, idx) => {
            const isExcluded = excluded.has(section.id);
            const isAppendix =
              section.section_type === 'appendix' || section.section_type === 'back_matter';
            return (
              <div
                key={section.id}
                className={`border rounded-2xl p-4 flex items-center gap-3 transition-all ${
                  isExcluded
                    ? 'border-gray-100 bg-gray-50 opacity-50'
                    : 'border-gray-200 bg-white'
                }`}
              >
                <div className="flex flex-col gap-1">
                  <button
                    onClick={() => moveUp(idx)}
                    disabled={idx === 0}
                    className="p-1 rounded-lg hover:bg-gray-100 disabled:opacity-30 text-[#888888]"
                    title="Move up"
                  >
                    <ArrowUp size={13} />
                  </button>
                  <button
                    onClick={() => moveDown(idx)}
                    disabled={idx === sections.length - 1}
                    className="p-1 rounded-lg hover:bg-gray-100 disabled:opacity-30 text-[#888888]"
                    title="Move down"
                  >
                    <ArrowDown size={13} />
                  </button>
                </div>

                <div className="w-8 h-8 rounded-xl bg-[#F4F2EC] flex items-center justify-center text-xs font-bold text-[#6A8776] shrink-0">
                  {idx + 1}
                </div>

                <div className="flex-1 min-w-0">
                  <div className="font-medium text-sm truncate">
                    {section.heading || section.title || `Section ${idx + 1}`}
                  </div>
                  <div className="flex items-center gap-2 mt-0.5">
                    <span className="text-xs text-[#888888] capitalize">
                      {section.section_type?.replace('_', ' ') || 'body'}
                    </span>
                    {isAppendix && (
                      <span className="text-xs px-1.5 py-0.5 bg-amber-50 text-amber-700 rounded-lg">
                        Appendix
                      </span>
                    )}
                    <span className={`text-xs px-1.5 py-0.5 rounded-lg capitalize ${
                      section.status === 'approved' || section.review_status === 'APPROVED'
                        ? 'bg-green-50 text-green-700'
                        : 'bg-gray-100 text-gray-500'
                    }`}>
                      {section.status || section.review_status?.toLowerCase() || 'pending'}
                    </span>
                  </div>
                </div>

                <button
                  onClick={() => toggleExclude(section.id)}
                  className={`flex items-center gap-1 px-3 py-1.5 rounded-xl text-xs font-medium transition-colors ${
                    isExcluded
                      ? 'bg-gray-100 text-[#888888] hover:bg-green-50 hover:text-green-700'
                      : 'bg-[#E8F0EB] text-[#355846] hover:bg-red-50 hover:text-red-600'
                  }`}
                >
                  {isExcluded ? (
                    <><ToggleLeft size={12} /> Include</>
                  ) : (
                    <><ToggleRight size={12} /> Exclude</>
                  )}
                </button>

                <button
                  onClick={() => navigate(`/workspace/${id}`)}
                  className="p-1.5 rounded-xl hover:bg-gray-100 text-[#888888]"
                  title="View in workspace"
                >
                  <ChevronRight size={14} />
                </button>
              </div>
            );
          })}
        </div>

        <aside className="w-72 shrink-0 bg-white border-l border-gray-100 flex flex-col p-6 gap-6 overflow-y-auto">
          <div className="space-y-3">
            <h3 className="font-semibold text-sm">Assemble Mode</h3>
            {ASSEMBLE_MODES.map((mode) => (
              <button
                key={mode.key}
                onClick={() => setAssembleMode(mode.key)}
                className={`w-full text-left border rounded-xl p-3 transition-colors ${
                  assembleMode === mode.key
                    ? 'border-[#6A8776] bg-[#F0F6F2]'
                    : 'border-gray-200 hover:border-gray-300'
                }`}
              >
                <div className="font-medium text-sm">{mode.label}</div>
                <div className="text-xs text-[#888888] mt-0.5">{mode.description}</div>
              </button>
            ))}

            {assembleError && (
              <div className="text-xs text-red-600 bg-red-50 rounded-xl px-3 py-2">{assembleError}</div>
            )}
            {assembleSuccess && (
              <div className="text-xs text-green-700 bg-green-50 rounded-xl px-3 py-2 flex items-center gap-1">
                <CheckCircle2 size={12} /> Draft assembled!
              </div>
            )}

            <button
              onClick={handleAssemble}
              disabled={assembling || assembleSuccess}
              className="w-full px-4 py-2 rounded-xl bg-[#6A8776] text-white text-sm font-medium hover:bg-[#5a7366] disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {assembling && <Loader2 size={14} className="animate-spin" />}
              {assembling ? 'Assembling…' : 'Re-assemble Draft'}
            </button>
          </div>

          <div className="border-t border-gray-100 pt-6 space-y-3">
            <h3 className="font-semibold text-sm">Generate Final Manuscript</h3>
            <p className="text-xs text-[#888888]">
              Exports a DOCX with your current section order and publishing settings applied.
            </p>

            <button
              onClick={() => { handleSaveOrder(); handleExport(); }}
              disabled={exporting}
              className="w-full px-4 py-2 rounded-xl bg-[#222222] text-white text-sm font-medium hover:bg-[#333] disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {exporting ? (
                <><Loader2 size={14} className="animate-spin" /> Generating…</>
              ) : (
                <><FileText size={14} /> Generate Manuscript (DOCX)</>
              )}
            </button>

            {exportError && (
              <div className="text-xs text-red-600 bg-red-50 rounded-xl px-3 py-2">{exportError}</div>
            )}

            {downloadUrl && (
              <a
                href={downloadUrl}
                download="manuscript.docx"
                className="w-full flex items-center justify-center gap-2 px-4 py-2 rounded-xl bg-green-600 text-white text-sm font-medium hover:bg-green-700"
              >
                <Download size={14} /> Download DOCX
              </a>
            )}
          </div>
        </aside>
      </div>
    </main>
  );
}
