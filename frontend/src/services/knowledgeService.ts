import type { KnowledgeDocument, KnowledgeSearchHit } from "../types/domain";
import { apiClient, type ApiClient } from "./apiClient";

export class KnowledgeService {
  private readonly client: ApiClient;

  constructor(client: ApiClient = apiClient) {
    this.client = client;
  }

  listDocuments(): Promise<KnowledgeDocument[]> {
    return this.client.request<KnowledgeDocument[]>("/api/v1/knowledge/documents");
  }

  ingestDocument(payload: {
    title: string;
    content: string;
    source_type?: string;
  }): Promise<KnowledgeDocument> {
    return this.client.request<KnowledgeDocument>("/api/v1/knowledge/documents", {
      method: "POST",
      body: payload,
    });
  }

  uploadFile(file: File, title?: string): Promise<KnowledgeDocument> {
    const formData = new FormData();
    formData.append("file", file);
    if (title?.trim()) {
      formData.append("title", title.trim());
    }
    return this.client.request<KnowledgeDocument>("/api/v1/knowledge/upload", {
      method: "POST",
      body: formData,
    });
  }

  search(query: string, limit = 5): Promise<KnowledgeSearchHit[]> {
    const qs = `?query=${encodeURIComponent(query.trim())}&limit=${limit}`;
    return this.client.request<KnowledgeSearchHit[]>(`/api/v1/knowledge/search${qs}`);
  }

  deleteDocument(documentId: string): Promise<void> {
    return this.client.request<void>(`/api/v1/knowledge/documents/${documentId}`, {
      method: "DELETE",
    });
  }
}

export const knowledgeService = new KnowledgeService();
