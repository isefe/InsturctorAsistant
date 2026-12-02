import type { ChatApiResponse, ChatMessage } from "./types";

const API_URL = "http://localhost:8000/api/chat";

export async function sendChatMessage(
  message: string,
  history: ChatMessage[],
): Promise<ChatApiResponse> {
  const response = await fetch(API_URL, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      message,
      history: history.map(({ role, content }) => ({ role, content })),
    }),
  });

  try {
    return (await response.json()) as ChatApiResponse;
  } catch {
    throw new Error("Invalid backend response");
  }
}
