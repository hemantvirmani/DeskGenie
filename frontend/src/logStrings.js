/**
 * Centralized log strings for Desktop AI Agent frontend.
 * All log messages displayed in the Logs panel are defined here.
 * This makes it easy to update messaging and enables future localization.
 */

export const LogStrings = {
  // Separators
  LOG_SEPARATOR: '='.repeat(30),

  // Chat logs
  CHAT_PREFIX: 'Chat: "{preview}"',

  // Task logs
  TASK_STARTED: 'Task started (ID: {taskId}...)',

  // Error logs
  ERROR_PREFIX: 'Error: {error}',

  // Message placeholders
  NO_RESPONSE: 'No response',
};

// Helper function to format strings with placeholders
export const formatLog = (template, values) => {
  let result = template;
  for (const [key, value] of Object.entries(values)) {
    result = result.replace(`{${key}}`, value);
  }
  return result;
};
