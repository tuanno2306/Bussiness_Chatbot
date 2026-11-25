import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  Check,
  Database,
  Eye,
  FileText,
  Plus,
  RefreshCw,
  Save,
  Trash2,
} from 'lucide-react';

interface PolicyItem {
  filename: string;
  title: string;
  category: string;
  size_bytes: number;
  chunk_count: number;
  updated_at: string;
}

interface VectorDbStatus {
  collection: string;
  exists: boolean;
  sparse_vocab_size: number;
  hybrid_ready: boolean;
}

interface PreviewChunk {
  title: string;
  doc_id: string;
  content: string;
}

const API_BASE = 'http://localhost:8080/api/v1/admin/policies';

export const PolicyManagerSection: React.FC = () => {
  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [vectorStatus, setVectorStatus] = useState<VectorDbStatus | null>(null);
  const [selectedFile, setSelectedFile] = useState<string>('');
  const [isCreating, setIsCreating] = useState(false);
  const [newFilename, setNewFilename] = useState('');
  const [editorContent, setEditorContent] = useState('');
  const [previewChunks, setPreviewChunks] = useState<PreviewChunk[] | null>(null);

  const [loadingList, setLoadingList] = useState(false);
  const [saving, setSaving] = useState(false);
  const [alert, setAlert] = useState<{ type: 'success' | 'error'; msg: string } | null>(null);

  const fetchPolicies = async (selectFirst = false) => {
    setLoadingList(true);
    try {
      const res = await fetch(API_BASE);
      if (!res.ok) throw new Error('Không thể tải danh sách policy');
      const data = await res.json();
      setPolicies(data.policies || []);
      setVectorStatus(data.vector_db || null);
      if (selectFirst && data.policies?.length > 0 && !selectedFile) {
        await loadPolicyDetail(data.policies[0].filename);
      }
    } catch (err: any) {
      setAlert({ type: 'error', msg: err.message || 'Lỗi kết nối API Policy' });
    } finally {
      setLoadingList(false);
    }
  };

  const loadPolicyDetail = async (filename: string) => {
    setAlert(null);
    setPreviewChunks(null);
    setIsCreating(false);
    setSelectedFile(filename);
    try {
      const res = await fetch(`${API_BASE}/${encodeURIComponent(filename)}`);
      if (!res.ok) throw new Error('Không thể tải nội dung policy');
      const data = await res.json();
      setEditorContent(data.content || '');
    } catch (err: any) {
      setAlert({ type: 'error', msg: err.message || 'Lỗi tải chi tiết policy' });
    }
  };

  useEffect(() => {
    fetchPolicies(true);
  }, []);

  const handleStartCreate = () => {
    setIsCreating(true);
    setSelectedFile('');
    setNewFilename('07_chinh_sach_moi.md');
    setEditorContent('# 07. CHÍNH SÁCH MỚI NOVASPORT\n\n## 1. Quy định chung\n- Nội dung chi tiết...\n');
    setPreviewChunks(null);
    setAlert(null);
  };

  const handlePreview = async () => {
    const targetName = isCreating ? newFilename.trim() : selectedFile;
    if (!targetName) return;
    setAlert(null);
    try {
      const res = await fetch(`${API_BASE}/preview`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: targetName, content: editorContent }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Lỗi xem trước chunks');
      setPreviewChunks(data.chunks || []);
    } catch (err: any) {
      setAlert({ type: 'error', msg: err.message });
    }
  };

  const handleSaveAndSync = async () => {
    const targetName = isCreating ? newFilename.trim() : selectedFile;
    if (!targetName || !editorContent.trim()) {
      setAlert({ type: 'error', msg: 'Vui lòng nhập tên file .md và nội dung policy.' });
      return;
    }

    setSaving(true);
    setAlert(null);
    try {
      const url = isCreating ? API_BASE : `${API_BASE}/${encodeURIComponent(targetName)}`;
      const method = isCreating ? 'POST' : 'PUT';
      const payload = isCreating
        ? { filename: targetName, content: editorContent }
        : { content: editorContent };

      const res = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Đồng bộ Vector DB thất bại');

      setAlert({
        type: 'success',
        msg: `${data.message} (${data.total_chunks} chunks, ${data.vocab_size} BM25 tokens, ${data.elapsed_seconds}s)`,
      });
      setIsCreating(false);
      setSelectedFile(data.filename || targetName);
      setPreviewChunks(null);
      await fetchPolicies(false);
    } catch (err: any) {
      setAlert({ type: 'error', msg: err.message });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!selectedFile || isCreating) return;
    if (!window.confirm(`Xóa policy "${selectedFile}" và đồng bộ lại Milvus Vector DB?`)) return;

    setSaving(true);
    setAlert(null);
    try {
      const res = await fetch(`${API_BASE}/${encodeURIComponent(selectedFile)}`, {
        method: 'DELETE',
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Xóa policy thất bại');

      setAlert({ type: 'success', msg: data.message });
      setSelectedFile('');
      setEditorContent('');
      setPreviewChunks(null);
      await fetchPolicies(true);
    } catch (err: any) {
      setAlert({ type: 'error', msg: err.message });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-white border border-slate-200/90 rounded-2xl p-5 sm:p-6 shadow-sm">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-slate-100">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <div className="w-7 h-7 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center">
              <Database className="w-4 h-4" />
            </div>
            <h2 className="text-sm font-bold text-slate-900 tracking-tight">
              Quản Lý Tri Thức &amp; Policy (Milvus Hybrid Vector DB)
            </h2>
            {vectorStatus && (
              <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                {vectorStatus.hybrid_ready ? 'Hybrid Ready' : 'Dense Only'} • {vectorStatus.sparse_vocab_size} tokens
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Manager chỉnh sửa Markdown tại đây sẽ tự động re-chunk, cập nhật Dense + BM25 Sparse Vector và hot-reload Chatbot.
          </p>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-auto">
          <button
            onClick={() => fetchPolicies(false)}
            disabled={loadingList}
            className="px-3 py-2 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-semibold text-slate-700 flex items-center gap-1.5 transition cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingList ? 'animate-spin' : ''}`} />
            <span>Tải lại</span>
          </button>
          <button
            onClick={handleStartCreate}
            className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm flex items-center gap-1.5 transition cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Thêm Policy Mới</span>
          </button>
        </div>
      </div>

      {alert && (
        <div
          className={`mt-4 p-3 rounded-xl text-xs flex items-center gap-2 ${
            alert.type === 'success'
              ? 'bg-emerald-50 border border-emerald-200 text-emerald-700 font-medium'
              : 'bg-rose-50 border border-rose-200 text-rose-700'
          }`}
        >
          {alert.type === 'success' ? (
            <Check className="w-4 h-4 shrink-0 text-emerald-600" />
          ) : (
            <AlertCircle className="w-4 h-4 shrink-0" />
          )}
          <span>{alert.msg}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 mt-4">
        {/* Left: Policy File List */}
        <div className="lg:col-span-4 space-y-2 max-h-[460px] overflow-y-auto pr-1">
          {policies.map((p) => {
            const active = !isCreating && selectedFile === p.filename;
            return (
              <button
                key={p.filename}
                onClick={() => loadPolicyDetail(p.filename)}
                className={`w-full text-left p-3 rounded-xl border transition cursor-pointer ${
                  active
                    ? 'bg-indigo-50/70 border-indigo-300 shadow-xs'
                    : 'bg-slate-50/60 hover:bg-slate-100/70 border-slate-200/80'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <FileText className={`w-4 h-4 shrink-0 ${active ? 'text-indigo-600' : 'text-slate-400'}`} />
                    <span className="text-xs font-bold text-slate-900 truncate">{p.title}</span>
                  </div>
                  <span className="px-1.5 py-0.5 rounded-md text-[10px] font-mono font-semibold bg-white border border-slate-200 text-slate-600 shrink-0">
                    {p.chunk_count} chunks
                  </span>
                </div>
                <div className="mt-1.5 flex items-center justify-between text-[10px] text-slate-500 font-mono">
                  <span className="truncate">{p.filename}</span>
                  <span className="uppercase text-indigo-600 font-semibold">{p.category}</span>
                </div>
              </button>
            );
          })}
        </div>

        {/* Right: Markdown Editor & Preview */}
        <div className="lg:col-span-8 flex flex-col gap-3">
          {isCreating && (
            <div>
              <label className="block text-[11px] font-bold text-slate-600 mb-1">
                Tên file Policy mới (.md)
              </label>
              <input
                type="text"
                value={newFilename}
                onChange={(e) => setNewFilename(e.target.value)}
                placeholder="07_chinh_sach_bao_hanh.md"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-400"
              />
            </div>
          )}

          <textarea
            value={editorContent}
            onChange={(e) => setEditorContent(e.target.value)}
            rows={14}
            placeholder="Chọn một file Policy bên trái hoặc bấm Thêm Policy Mới..."
            className="w-full p-3.5 rounded-xl border border-slate-200 bg-slate-50/50 text-xs font-mono text-slate-800 leading-relaxed focus:outline-none focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-400"
          />

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <button
                onClick={handlePreview}
                disabled={saving || (!selectedFile && !isCreating)}
                className="px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer disabled:opacity-50"
              >
                <Eye className="w-3.5 h-3.5" />
                <span>Xem trước Chunks</span>
              </button>

              {!isCreating && selectedFile && (
                <button
                  onClick={handleDelete}
                  disabled={saving}
                  className="px-3 py-2 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-semibold flex items-center gap-1.5 transition cursor-pointer disabled:opacity-50"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Xóa</span>
                </button>
              )}
            </div>

            <button
              onClick={handleSaveAndSync}
              disabled={saving || (!selectedFile && !isCreating)}
              className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm flex items-center gap-1.5 transition cursor-pointer disabled:opacity-50"
            >
              {saving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
              <span>{saving ? 'Đang đồng bộ Milvus...' : 'Lưu & Đồng bộ Vector DB'}</span>
            </button>
          </div>

          {previewChunks && (
            <div className="mt-2 p-3.5 rounded-xl bg-slate-50 border border-slate-200 max-h-56 overflow-y-auto space-y-2">
              <div className="text-[11px] font-bold text-slate-700">
                Xem trước: {previewChunks.length} chunks sẽ được nạp vào Milvus
              </div>
              {previewChunks.map((c, idx) => (
                <div key={idx} className="p-2.5 rounded-lg bg-white border border-slate-200/80 text-[11px]">
                  <div className="font-bold text-indigo-700">{c.title}</div>
                  <div className="text-slate-600 mt-1 line-clamp-2 font-mono">{c.content}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
