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

  // Settings.jsx strings
  SETTINGS_TITLE: "Settings",
  SETTINGS_KEY: "OpenRouter key",
  SETTINGS_KEY_STATUS: {
    saved: "A key is saved. Paste a new one to replace it.",
    environment: "Using the key from the OPENROUTER_API_KEY environment variable.",
    missing: "Not every OpenRouter model has a key yet. Paste yours here.",
  },
  SETTINGS_KEY_LINK: "Get a key",
  SETTINGS_KEY_URL: "https://openrouter.ai/keys",
  SETTINGS_MODELS: "Models",
  SETTINGS_ROLES: {
    agent: { name: "Main assistant", help: "Answers you and uses the tools." },
    vision: { name: "Images and videos", help: "Must accept images. YouTube needs a Gemini model." },
    advisor: { name: "Advisor", help: "Helps with hard problems. Pick a strong model." },
  },
  SETTINGS_FOLDERS: "Folder names",
  SETTINGS_FOLDERS_HELP: "Short names that you can use in chat, such as \"list my finance folder\".",
  SETTINGS_FOLDER_NAME: "Name",
  SETTINGS_FOLDER_PATH: "Full path, such as C:\\Users\\You\\Finance",
  SETTINGS_FOLDER_ADD: "Add a folder",
  SETTINGS_FOLDER_REMOVE: "Remove",
  SETTINGS_OUTPUT_DIR: "Save new files to",
  SETTINGS_OUTPUT_DIR_HELP: "A full path, one of your folder names, or downloads, desktop or documents.",
  SETTINGS_MEMORY: "Memory",
  SETTINGS_MEMORY_HELP: "Remember past chats and facts about you.",
  SETTINGS_OPEN_FILE: "Open config.json",
  SETTINGS_OPEN_FILE_HELP: "For all other settings",
  SETTINGS_SAVE: "Save",
  SETTINGS_CANCEL: "Cancel",
  SETTINGS_UNREACHABLE: "DeskGenie did not answer. Is it still running?",

  // Accounts.jsx strings
  ACCOUNTS_TITLE: "Accounts",
  ACCOUNT_SIGNED_IN: "Signed in",
  ACCOUNT_SIGNED_OUT: "Not signed in",
  ACCOUNT_WAITING: "Waiting for you in the browser...",
  ACCOUNT_SIGN_IN: "Sign in",
  ACCOUNT_SIGN_OUT: "Sign out",
  ACCOUNT_TRY_AGAIN: "Try again",
  GOOGLE_HELP: "To use Gmail and Google Calendar, create your own free client at Google. This takes about 5 minutes, once.",
  GOOGLE_CHANGE: "Change the Google client",
  GOOGLE_SETUP_LINK: "Open Google's setup page",
  GOOGLE_SETUP_URL: "https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=web&isAgent=true",
  GOOGLE_STEP_PROJECT: " with the account you want to use, and create a new project.",
  GOOGLE_STEP_TYPE: "Check that the type is \"Web application\" and that \"Use this client for an AI-powered agent\" is selected.",
  GOOGLE_STEP_ADDRESS: "Add exactly this under \"Authorized redirect URIs\":",
  GOOGLE_COPY: "Copy",
  GOOGLE_COPIED: "Copied",
  GOOGLE_COPY_FAILED: "The address could not be copied. Select it and press Ctrl+C.",
  GOOGLE_STEP_PASTE: "Click Continue at Google, then paste the client ID and secret here.",
  GOOGLE_CLIENT_ID: "Client ID",
  GOOGLE_CLIENT_SECRET: "Client secret",
  GOOGLE_CONNECT: "Connect",

  // Schedules.jsx strings
  SCHEDULES_TITLE: "Scheduled skills",
  SCHEDULES_HELP: "To add one, ask in the chat, such as \"Run my morning briefing every weekday at 8\".",
  SCHEDULE_WHEN: "{days} at {time}",
  SCHEDULE_NEXT: ", next on {day}",
  SCHEDULE_EVERY_DAY: "Every day",
  SCHEDULE_DAYS: { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" },
  SCHEDULE_DELETE: "Delete the schedule",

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