export type ChatRole = "user" | "assistant";
export type Theme = "light" | "dark";

export interface ChunkSource {
  citation_id: string;
  course_code?: string;
  course_id?: string;
  chunk_id?: string;
  chunk_index?: number;
  score?: number;
  text?: string;
}

export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
  chunks?: ChunkSource[];
  chosen_courses?: string[];
  error?: string | null;
  createdAt?: string;
}

export interface Conversation {
  id: string;
  title: string;
  createdAt: string;
  updatedAt: string;
  messages: ChatMessage[];
}

export interface ChatApiResponse {
  answer: string;
  chosen_courses: string[];
  chunks: ChunkSource[];
  error: string | null;
}
