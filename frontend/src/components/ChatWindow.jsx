import { useState, useRef, useEffect } from 'react'
import MessageBubble from './MessageBubble'
import ChatInput from './ChatInput'
import { UIStrings } from '../uiStrings'
import { LogStrings, formatLog } from '../logStrings'

function ChatWindow({ messages, addMessage, updateLastMessage, addLog, setShowLogsPanel, onNewChat, activeGroupId }) {
  const [isLoading, setIsLoading] = useState(false)
  const [message, setMessage] = useState('')
  const textareaRef = useRef(null)
  const messagesEndRef = useRef(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  // Fill the message box without sending, so the user can change the example first
  const fillExample = (request) => {
    setMessage(request)
    textareaRef.current?.focus()
  }

  const handleSendMessage = async (content) => {
    const trimmed = content.trim()

    // Check for /new command (exact match, case-insensitive)
    if (trimmed.toLowerCase() === '/new') {
      if (onNewChat) onNewChat()
      return
    }

    // Add user message
    const userMessage = { role: 'user', content }
    addMessage(userMessage)
    setIsLoading(true)

    // Show logs panel and add initial log
    if (setShowLogsPanel) setShowLogsPanel(true)
    if (addLog) addLog(LogStrings.LOG_SEPARATOR, 'info')
    const preview = content.slice(0, 50) + (content.length > 50 ? '...' : '')
    if (addLog) addLog(formatLog(LogStrings.CHAT_PREFIX, { preview }), 'question')

    // Add placeholder for assistant response
    const assistantPlaceholder = { role: 'assistant', content: '', status: 'loading' }
    addMessage(assistantPlaceholder)

    try {
      const response = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: content,
          chat_id: activeGroupId ?? null,
        })
      })

      if (!response.ok) throw new Error('Failed to send message')

      const { task_id } = await response.json()
      if (addLog) addLog(formatLog(LogStrings.TASK_STARTED, { taskId: task_id.slice(0, 8) }), 'info')

      // Connect to SSE stream for real-time logs
      const eventSource = new EventSource(`/api/task/${task_id}/logs/stream`)

      eventSource.onmessage = (event) => {
        try {
          const logEntry = JSON.parse(event.data)

          if (logEntry.error) {
            if (addLog) addLog(logEntry.error, 'error')
            return
          }

          // Map log levels to display types
          const levelMap = {
            'info': 'info',
            'question': 'question',
            'error': 'error',
            'warning': 'warning',
            'success': 'success',
            'tool': 'tool',
            'step': 'step',
            'result': 'result',
            'debug': 'info'
          }

          const displayType = levelMap[logEntry.level] || 'info'
          if (addLog) addLog(logEntry.message, displayType)
        } catch (e) {
          // Ignore parse errors (might be keepalive)
        }
      }

      eventSource.onerror = () => {
        eventSource.close()
      }

      let shownQuestionId = null

      // Poll for response (SSE is for logs, polling is for final result)
      const pollInterval = setInterval(async () => {
        try {
          const statusRes = await fetch(`/api/task/${task_id}`)
          const statusData = await statusRes.json()

          if (statusData.status === 'completed') {
            clearInterval(pollInterval)
            eventSource.close()
            setIsLoading(false)
            updateLastMessage({
              role: 'assistant',
              content: statusData.result || LogStrings.NO_RESPONSE
            })
          } else if (statusData.status === 'error') {
            clearInterval(pollInterval)
            eventSource.close()
            setIsLoading(false)
            if (addLog) addLog(formatLog(LogStrings.ERROR_PREFIX, { error: statusData.error }), 'error')
            updateLastMessage({
              role: 'assistant',
              content: formatLog(LogStrings.ERROR_PREFIX, { error: statusData.error })
            })
          } else if ((statusData.confirmation?.id ?? null) !== shownQuestionId) {
            // A tool started or stopped waiting for a yes or no
            shownQuestionId = statusData.confirmation?.id ?? null
            updateLastMessage({
              ...assistantPlaceholder,
              confirmation: statusData.confirmation && { ...statusData.confirmation, taskId: task_id }
            })
          }
        } catch (err) {
          clearInterval(pollInterval)
          eventSource.close()
          setIsLoading(false)
          if (addLog) addLog(formatLog(LogStrings.ERROR_PREFIX, { error: err.message }), 'error')
          updateLastMessage({
            role: 'assistant',
            content: formatLog(LogStrings.ERROR_PREFIX, { error: err.message })
          })
        }
      }, 1000)
    } catch (error) {
      setIsLoading(false)
      if (addLog) addLog(formatLog(LogStrings.ERROR_PREFIX, { error: error.message }), 'error')
      updateLastMessage({
        role: 'assistant',
        content: formatLog(LogStrings.ERROR_PREFIX, { error: error.message })
      })
    }
  }

  return (
    <div className="flex flex-col h-full">
      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.length === 0 ? (
          <div className="flex items-center justify-center min-h-full">
            <div className="text-center text-slate-400 max-w-3xl">
              <p className="text-lg mb-2">{UIStrings.WELCOME_TITLE}</p>
              <p className="text-sm">{UIStrings.WELCOME_SUBTITLE}</p>
              <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-3 mt-6 text-left">
                {UIStrings.WELCOME_EXAMPLES.map(({ icon, title, request }) => (
                  <button
                    key={title}
                    onClick={() => fillExample(request)}
                    className="flex flex-col p-4 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-lg transition-colors text-left"
                  >
                    <span className="font-medium text-slate-200 mb-1">{icon} {title}</span>
                    <span className="text-sm">{request}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <>
            {messages.map((message, index) => (
              <MessageBubble key={index} message={message} />
            ))}
            <div ref={messagesEndRef} />
          </>
        )}
      </div>

      {/* Input */}
      <ChatInput
        message={message}
        setMessage={setMessage}
        textareaRef={textareaRef}
        onSendMessage={handleSendMessage}
        disabled={isLoading}
      />
    </div>
  )
}

export default ChatWindow
