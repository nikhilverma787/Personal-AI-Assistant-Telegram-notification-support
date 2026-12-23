import { makeAutoObservable, runInAction } from "mobx";
import { KnowledgeService, knowledgeService } from "../services/knowledgeService";
import type { KnowledgeDocument, KnowledgeSearchHit } from "../types/domain";

export class KnowledgeStore {
  documents: KnowledgeDocument[] = [];
  searchHits: KnowledgeSearchHit[] = [];
  searchQuery = "";
  isLoading = false;
  isSubmitting = false;
  isSearching = false;
  errorMessage: string | null = null;
  successMessage: string | null = null;
  private activeToken = 0;
  private searchToken = 0;
  private sessionEpoch = 0;
  private readonly knowledgeApi: KnowledgeService;

  constructor(knowledgeApi: KnowledgeService = knowledgeService) {
    this.knowledgeApi = knowledgeApi;
    makeAutoObservable<KnowledgeStore, "knowledgeApi" | "sessionEpoch">(
      this,
      { knowledgeApi: false, sessionEpoch: false },
      { autoBind: true },
    );
  }

  clearFeedback(): void {
    this.errorMessage = null;
    this.successMessage = null;
  }

  clearSearch(): void {
    this.searchToken += 1;
    this.searchQuery = "";
    this.searchHits = [];
    this.isSearching = false;
  }

  async loadDocuments(): Promise<void> {
    if (this.isLoading) return;
    const token = ++this.activeToken;
    const epoch = this.sessionEpoch;
    this.isLoading = true;
    this.errorMessage = null;
    try {
      const items = await this.knowledgeApi.listDocuments();
      runInAction(() => {
        if (token !== this.activeToken || epoch !== this.sessionEpoch) return;
        this.documents = items;
        this.isLoading = false;
      });
    } catch (error) {
      runInAction(() => {
        if (token !== this.activeToken || epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to load knowledge documents.";
        this.isLoading = false;
      });
    }
  }

  async ingestNote(payload: { title: string; content: string }): Promise<boolean> {
    if (this.isSubmitting) return false;
    const epoch = this.sessionEpoch;
    this.isSubmitting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      const created = await this.knowledgeApi.ingestDocument({
        title: payload.title,
        content: payload.content,
        source_type: "note",
      });
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.activeToken += 1;
        this.isLoading = false;
        this.documents = [created, ...this.documents];
        this.successMessage = `Indexed "${created.title}" (${created.chunk_count} chunk${created.chunk_count === 1 ? "" : "s"}).`;
        this.isSubmitting = false;
      });
      return epoch === this.sessionEpoch;
    } catch (error) {
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to index document.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async uploadFile(file: File, title?: string): Promise<boolean> {
    if (this.isSubmitting) return false;
    const epoch = this.sessionEpoch;
    this.isSubmitting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      const created = await this.knowledgeApi.uploadFile(file, title);
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.activeToken += 1;
        this.isLoading = false;
        this.documents = [created, ...this.documents];
        this.successMessage = `Uploaded and indexed "${created.title}" (${created.chunk_count} chunk${created.chunk_count === 1 ? "" : "s"}).`;
        this.isSubmitting = false;
      });
      return epoch === this.sessionEpoch;
    } catch (error) {
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to upload knowledge file.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  async search(query: string): Promise<void> {
    const trimmed = query.trim();
    const token = ++this.searchToken;
    const epoch = this.sessionEpoch;
    this.searchQuery = query;
    if (!trimmed) {
      this.searchHits = [];
      this.isSearching = false;
      return;
    }
    this.isSearching = true;
    this.errorMessage = null;
    try {
      const hits = await this.knowledgeApi.search(trimmed, 8);
      runInAction(() => {
        if (token !== this.searchToken || epoch !== this.sessionEpoch) return;
        this.searchHits = hits;
        this.isSearching = false;
      });
    } catch (error) {
      runInAction(() => {
        if (token !== this.searchToken || epoch !== this.sessionEpoch) return;
        this.searchHits = [];
        this.errorMessage =
          error instanceof Error ? error.message : "Knowledge search failed.";
        this.isSearching = false;
      });
    }
  }

  async deleteDocument(documentId: string): Promise<boolean> {
    if (this.isSubmitting) return false;
    const epoch = this.sessionEpoch;
    this.isSubmitting = true;
    this.errorMessage = null;
    this.successMessage = null;
    try {
      await this.knowledgeApi.deleteDocument(documentId);
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.activeToken += 1;
        this.isLoading = false;
        this.documents = this.documents.filter((d) => d.id !== documentId);
        this.searchHits = this.searchHits.filter((h) => h.document_id !== documentId);
        this.successMessage = "Knowledge document deleted.";
        this.isSubmitting = false;
      });
      return epoch === this.sessionEpoch;
    } catch (error) {
      runInAction(() => {
        if (epoch !== this.sessionEpoch) return;
        this.errorMessage =
          error instanceof Error ? error.message : "Failed to delete document.";
        this.isSubmitting = false;
      });
      return false;
    }
  }

  reset(): void {
    this.sessionEpoch += 1;
    this.activeToken += 1;
    this.searchToken += 1;
    this.documents = [];
    this.searchHits = [];
    this.searchQuery = "";
    this.isLoading = false;
    this.isSubmitting = false;
    this.isSearching = false;
    this.errorMessage = null;
    this.successMessage = null;
  }
}
