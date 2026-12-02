export const UI_TEXT = {
  appTitle: "Course Teaching Assistant",
  appSubtitle: "Course-aware teaching support",
  newChat: "New Chat",
  activeConversation: "Active conversation",
  recentConversations: "Recent conversations",
  emptyStateEyebrow: "Welcome",
  emptyStateTitle: "How can I help with your course?",
  emptyStateSubtitle:
    "Ask about course content, weekly plans, retrieved chunks, or classroom-aware teaching suggestions.",
  examplePrompts: [
    "How should BLG312 week 4 be taught?",
    "Give classroom-aware suggestions for Operating Systems",
    "Which topics might students struggle with in Computer Vision?",
  ],
  inputPlaceholder:
    "Ask about a course, weekly plan, or classroom profile...",
  send: "Send",
  preparingAnswer: "Preparing answer...",
  backendConnectionError:
    "Could not connect to the backend. Make sure the FastAPI server is running.",
  genericError: "Something went wrong while generating the answer.",
  selectedCourses: "Selected courses",
  viewSources: "View Sources",
  retrievedSources: "Retrieved Sources",
  retrievedSourcesSubtitle:
    "Retrieved chunks used for this assistant response",
  close: "Close",
  lightMode: "Light Mode",
  darkMode: "Dark Mode",
  noMessages: "No messages yet",
  chunkLabels: {
    citation: "Citation",
    course: "Course",
    courseId: "Course ID",
    chunkId: "Chunk ID",
    chunkIndex: "Chunk Index",
    score: "Score",
    text: "Text",
    emptyText: "(Empty chunk text)",
  },
  assistantLabel: "Teaching Assistant",
  assistantErrorPrefix: "**Error:**",
} as const;
