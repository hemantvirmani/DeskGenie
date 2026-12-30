/**
 * Centralized UI strings for Desktop AI Agent frontend.
 * All user-facing strings displayed in the React components are defined here.
 * This makes it easy to update messaging and enables future localization.
 */

export const UIStrings = {
  // App.jsx strings
  APP_TITLE: "DeskGenie",
  CHAT_HISTORY_TITLE: "Chats",
  VERSION_INFO: "DeskGenie v1.0.0",
  LOGS_TITLE: "DeskGenie's Thoughts",
  LOGS_SUBTITLE: "Pondering and Ruminating...",
  CLEAR_LOGS: "Clear",
  CLEAR_LOGS_TOOLTIP: "Clear logs",
  LOGS_PLACEHOLDER: "Logs will appear here when you chat",

  // ChatGroupList.jsx strings
  NEW_CHAT_BUTTON: "New Chat",
  RENAME_CHAT: "Rename",
  DELETE_CHAT: "Delete",
  UNREAD_CHAT: "New reminder or scheduled task result",

  // ChatInput.jsx strings
  INPUT_PLACEHOLDER: "Ask a question or give a command...",

  // ChatWindow.jsx strings
  WELCOME_TITLE: "Welcome to DeskGenie!",
  WELCOME_SUBTITLE: "Ask a question or give a command, or pick an example to edit and send.",
  WELCOME_EXAMPLES: [
    { icon: "📄", title: "PDFs", request: "Find the newest PDF in my Downloads folder and summarize it" },
    { icon: "🖼️", title: "Images", request: "Combine all the images in my Downloads folder into one PDF" },
    { icon: "📁", title: "Files", request: "Find duplicate files in my Documents folder" },
    { icon: "📊", title: "Data", request: "Find the newest Excel or CSV file in my Downloads folder and tell me what is in it" },
    { icon: "🔎", title: "Web", request: "What are today's top technology headlines?" },
    { icon: "🚀", title: "Open", request: "Open my Downloads folder" },
  ],

  // MessageBubble.jsx strings
  PROCESSING_TEXT: "Processing...",
  INTERRUPTED_TEXT: "Processing was interrupted (server restarted)",

  // ConfirmationBox.jsx strings
  CONFIRM_YES: "Yes, go ahead",
  CONFIRM_NO: "No, cancel",
  CONFIRM_FAILED: "Your answer was not received. The question may have expired.",

};