import { useState, useRef, useEffect } from 'react'
import { FileText, Files, FolderOpen, Globe, Image, Table } from 'lucide-react'
import MessageBubble from './MessageBubble'
import ChatInput from './ChatInput'
import Logo from './Logo'
import { sendMessage } from '../api'
import { UIStrings } from '../uiStrings'
import { LogStrings, formatLog } from '../logStrings'

const EXAMPLE_ICONS = [FileText, Image, Files, Table, Globe, FolderOpen]

function ChatWindow({ messages, addMessage, updateLastMessage, addLog, onNewChat, activeGroupId }) {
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

    // Add initial log
    if (addLog) addLog(LogStrings.LOG_SEPARATOR, 'info')
    const preview = content.slice(0, 50) + (content.length > 50 ? '...' : '')
    if (addLog) addLog(formatLog(LogStrings.CHAT_PREFIX, { preview }), 'question')

    // Add placeholder for assistant response
    const assistantPlaceholder = { role: 'assistant', content: '', status: 'loading' }
    addMessage(assistantPlaceholder)

    const showEvent = ({ taskId, log, question }) => {
      if (log) {
        if (addLog) addLog(log.message, log.level === 'debug' ? 'info' : log.level)
      } else {
        // A tool started or stopped waiting for a yes or no
        updateLastMessage({ ...assistantPlaceholder, confirmation: question && { ...question, taskId } })
      }
    }

    try {
      const answer = await sendMessage(content, activeGroupId ?? null, showEvent)
      updateLastMessage({ role: 'assistant', content: answer || LogStrings.NO_RESPONSE })
    } catch (error) {
      const text = formatLog(LogStrings.ERROR_PREFIX, { error: error.message })
      if (addLog) addLog(text, 'error')
      updateLastMessage({ role: 'assistant', content: text })
    }
    setIsLoading(false)
  }

  return (
    <div className="flex flex-col h-full">
      {/* Messages */}
      <div className="flex-1 overflow-y-auto [scrollbar-gutter:stable_both-edges]">
        <div className="max-w-[760px] mx-auto px-6 pt-3 pb-8 flex flex-col gap-6">
          {messages.length === 0 ? (
            <div className="pt-[7vh]">
              <h2 className="mb-2 flex items-center gap-3.5 font-serif text-[34px] leading-tight">
                <Logo className="w-11 h-auto flex-shrink-0" />
                {UIStrings.WELCOME_TITLE}
              </h2>
              <p className="mb-6 text-mute">{UIStrings.WELCOME_SUBTITLE}</p>
              <div className="grid lg:grid-cols-2 gap-3">
                {UIStrings.WELCOME_EXAMPLES.map(({ title, request }, index) => {
                  const Icon = EXAMPLE_ICONS[index]
                  return (
                    <button
                      key={title}
                      onClick={() => fillExample(request)}
                      className="example"
                    >
                      <span className="example-icon"><Icon className="w-[18px] h-[18px]" strokeWidth={1.75} /></span>
                      <span>
                        <span className="block font-medium">{title}</span>
                        <span className="block text-mute">{request}</span>
                      </span>
                    </button>
                  )
                })}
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
