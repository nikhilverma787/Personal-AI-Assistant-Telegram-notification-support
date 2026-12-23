import { observer } from "mobx-react-lite";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ConfirmDialog } from "../../components/ConfirmDialog";
import { StatusBadge } from "../../components/StatusBadge";
import { useStores } from "../../hooks/useStores";
import type { KnowledgeDocument } from "../../types/domain";
import { formatDateTimeInTimezone } from "../../utils/datetime";

export const KnowledgePage = observer(function KnowledgePage() {
  const { knowledgeStore, authStore } = useStores();

  const [noteTitle, setNoteTitle] = useState("");
  const [noteContent, setNoteContent] = useState("");
  const [uploadTitle, setUploadTitle] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [searchInput, setSearchInput] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [docToDelete, setDocToDelete] = useState<KnowledgeDocument | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    knowledgeStore.clearFeedback();
    void knowledgeStore.loadDocuments();
    return () => {
      knowledgeStore.clearSearch();
    };
  }, [knowledgeStore]);

  const handleIngestNote = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (!noteTitle.trim() || !noteContent.trim()) {
      setFormError("Both note title and content are required.");
      return;
    }
    const ok = await knowledgeStore.ingestNote({
      title: noteTitle.trim(),
      content: noteContent.trim(),
    });
    if (ok) {
      setNoteTitle("");
      setNoteContent("");
    }
  };

  const handleUploadFile = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (!selectedFile) return;
    const ok = await knowledgeStore.uploadFile(selectedFile, uploadTitle);
    if (ok) {
      setSelectedFile(null);
      setUploadTitle("");
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    }
  };

  const handleSearch = async (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    await knowledgeStore.search(searchInput);
  };

  const handleClearSearch = () => {
    setSearchInput("");
    knowledgeStore.clearSearch();
  };

  const handleConfirmDelete = async () => {
    if (!docToDelete) return;
    const id = docToDelete.id;
    setFormError(null);
    setDocToDelete(null);
    await knowledgeStore.deleteDocument(id);
  };

  const errorBanner = formError || knowledgeStore.errorMessage;

  return (
    <section aria-labelledby="knowledge-heading" className="space-y-6">
      <div>
        <h2 id="knowledge-heading" className="text-2xl font-semibold text-slate-900">
          Knowledge Base (Hybrid RAG)
        </h2>
        <p className="mt-1 text-sm text-slate-600">
          Upload notes or documents so your AI Assistant retrieves grounded answers via
          pgvector semantic similarity + full-text search.
        </p>
      </div>

      {errorBanner ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800"
        >
          {errorBanner}
        </div>
      ) : null}

      {!errorBanner && knowledgeStore.successMessage ? (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800"
        >
          {knowledgeStore.successMessage}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <form
          onSubmit={(e) => void handleIngestNote(e)}
          className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
        >
          <h3 className="text-base font-semibold text-slate-900">Add Knowledge Note</h3>
          <div>
            <label
              htmlFor="knowledge-note-title"
              className="block text-sm font-medium text-slate-700"
            >
              Title
            </label>
            <input
              id="knowledge-note-title"
              type="text"
              required
              value={noteTitle}
              onChange={(e) => setNoteTitle(e.target.value)}
              placeholder="Project Architecture & Deployment Notes"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>
          <div>
            <label
              htmlFor="knowledge-note-content"
              className="block text-sm font-medium text-slate-700"
            >
              Content
            </label>
            <textarea
              id="knowledge-note-content"
              rows={4}
              required
              value={noteContent}
              onChange={(e) => setNoteContent(e.target.value)}
              placeholder="Paste policies, SOPs, meeting notes, or reference guides..."
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            disabled={
              knowledgeStore.isSubmitting || !noteTitle.trim() || !noteContent.trim()
            }
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {knowledgeStore.isSubmitting ? "Indexing..." : "Index note"}
          </button>
        </form>

        <form
          onSubmit={(e) => void handleUploadFile(e)}
          className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-xs"
        >
          <h3 className="text-base font-semibold text-slate-900">Upload Document</h3>
          <p className="text-xs text-slate-500">
            Supported formats: .txt, .md, .csv, .json, .pdf (max 2 MiB).
          </p>
          <div>
            <label
              htmlFor="knowledge-upload-title"
              className="block text-sm font-medium text-slate-700"
            >
              Custom title (optional)
            </label>
            <input
              id="knowledge-upload-title"
              type="text"
              value={uploadTitle}
              onChange={(e) => setUploadTitle(e.target.value)}
              placeholder="Defaults to filename"
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
            />
          </div>
          <div>
            <label
              htmlFor="knowledge-upload-file"
              className="block text-sm font-medium text-slate-700"
            >
              Document file
            </label>
            <input
              ref={fileInputRef}
              id="knowledge-upload-file"
              type="file"
              accept=".txt,.md,.markdown,.csv,.json,.pdf"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              className="mt-1 block w-full text-sm text-slate-600 file:mr-3 file:rounded-md file:border file:border-slate-300 file:bg-slate-50 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-slate-700 hover:file:bg-slate-100"
            />
          </div>
          <button
            type="submit"
            disabled={knowledgeStore.isSubmitting || !selectedFile}
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {knowledgeStore.isSubmitting ? "Uploading..." : "Upload & index"}
          </button>
        </form>
      </div>

      <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h3 className="text-base font-semibold text-slate-900">Test Hybrid Retrieval</h3>
        <form onSubmit={(e) => void handleSearch(e)} className="flex flex-wrap gap-2">
          <input
            aria-label="Search knowledge base"
            type="search"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Ask a question across your indexed documents..."
            className="min-w-56 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
          />
          <button
            type="submit"
            disabled={knowledgeStore.isSearching || !searchInput.trim()}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            {knowledgeStore.isSearching ? "Searching..." : "Search RAG"}
          </button>
          {searchInput || knowledgeStore.searchHits.length > 0 ? (
            <button
              type="button"
              onClick={handleClearSearch}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50"
            >
              Clear
            </button>
          ) : null}
        </form>

        {knowledgeStore.searchHits.length > 0 ? (
          <ul className="space-y-2.5">
            {knowledgeStore.searchHits.map((hit) => (
              <li
                key={hit.chunk_id}
                className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-slate-900">
                    {hit.document_title} (chunk #{hit.chunk_index + 1})
                  </span>
                  <div className="flex items-center gap-1.5">
                    <StatusBadge label={hit.match_type} variant="neutral" />
                    <span className="text-xs text-slate-500">
                      score {hit.score.toFixed(4)}
                    </span>
                  </div>
                </div>
                <p className="mt-1.5 whitespace-pre-wrap text-xs text-slate-700">
                  {hit.content}
                </p>
              </li>
            ))}
          </ul>
        ) : null}
      </div>

      <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-semibold text-slate-900">
            Indexed Documents ({knowledgeStore.documents.length})
          </h3>
          <button
            type="button"
            onClick={() => void knowledgeStore.loadDocuments()}
            disabled={knowledgeStore.isLoading}
            className="rounded-md border border-slate-300 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Refresh
          </button>
        </div>

        {knowledgeStore.isLoading && knowledgeStore.documents.length === 0 ? (
          <p className="text-sm text-slate-500">Loading documents...</p>
        ) : knowledgeStore.documents.length === 0 ? (
          <p className="text-sm text-slate-500">
            No knowledge documents indexed yet. Add a note or upload a file above.
          </p>
        ) : (
          <ul className="space-y-2">
            {knowledgeStore.documents.map((doc) => (
              <li
                key={doc.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2.5 text-sm"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-slate-900">{doc.title}</span>
                    <StatusBadge label={doc.source_type} variant="neutral" />
                    <span className="text-xs text-slate-500">
                      {doc.chunk_count} chunk{doc.chunk_count === 1 ? "" : "s"}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-500">
                    Indexed{" "}
                    {formatDateTimeInTimezone(doc.created_at, authStore.userTimezone)}
                  </p>
                </div>
                <button
                  type="button"
                  disabled={knowledgeStore.isSubmitting}
                  onClick={() => setDocToDelete(doc)}
                  className="rounded-md border border-rose-200 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-50 disabled:opacity-60"
                >
                  Delete
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <ConfirmDialog
        open={docToDelete !== null}
        title="Delete knowledge document"
        description={
          docToDelete
            ? `Permanently delete "${docToDelete.title}" and all indexed chunks?`
            : ""
        }
        confirmLabel="Delete document"
        isBusy={knowledgeStore.isSubmitting}
        onConfirm={() => void handleConfirmDelete()}
        onCancel={() => setDocToDelete(null)}
      />
    </section>
  );
});
