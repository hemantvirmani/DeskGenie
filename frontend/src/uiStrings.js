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

  // ChatInput.jsx strings
  INPUT_PLACEHOLDER: "Ask a question or give a command...",

  // ChatWindow.jsx strings
  WELCOME_TITLE: "Welcome to DeskGenie!",
  WELCOME_SUBTITLE: "Ask a question or give a command to get started.",

  // MessageBubble.jsx strings
  PROCESSING_TEXT: "Processing...",
  INTERRUPTED_TEXT: "Processing was interrupted (server restarted)",

  // ConfirmationBox.jsx strings
  CONFIRM_YES: "Yes, go ahead",
  CONFIRM_NO: "No, cancel",
  CONFIRM_FAILED: "Your answer was not received. The question may have expired.",

};