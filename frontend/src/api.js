// Calls the functions of GenieApi in app/genie_api.py. Each returns a promise.
// If Python raises an exception, the promise fails with its message.

const ready = new Promise(resolve => {
  if (window.pywebview?.api) resolve()
  else window.addEventListener('pywebviewready', resolve, { once: true })
})

export const api = new Proxy({}, {
  get: (_, name) => async (...args) => {
    await ready
    return window.pywebview.api[name](...args)
  }
})

const listeners = {}

// Python calls this with the logs and questions of a running request
window.onDeskGenieEvent = ({ taskId, ...event }) => listeners[taskId]?.(event)

// Sends a message and returns the answer. Until then, onEvent gets { log } and { question } events.
export const sendMessage = async (message, chatId, onEvent) => {
  const taskId = `${Date.now()}-${Math.random().toString(36).slice(2)}`
  listeners[taskId] = (event) => onEvent({ ...event, taskId })
  try {
    return await api.send_message(taskId, message, chatId)
  } finally {
    delete listeners[taskId]
  }
}
