import { useState, useRef, useEffect } from 'react'
import { FileText, Files, FolderOpen, Globe, Image, Table, X } from 'lucide-react'
import MessageBubble from './MessageBubble'
import ChatInput from './ChatInput'
import Logo from './Logo'
import { UIStrings } from '../uiStrings'

const EXAMPLE_ICONS = [FileText, Image, Files, Table, Globe, FolderOpen]

function ChatWindow({ chatId, messages, queue, isRunning, onSend, onStop, onRemoveNext, onNewChat }) {
  const [message, setMessage] = useState('')
  const textareaRef = useRef(null)
  const messagesEndRef = useRef(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  // Not for every new step, since the user may be reading further up
  const { status, confirmation } = messages.at(-1) ?? {}
  useEffect(() => {
    scrollToBottom()
  }, [chatId, messages.length, status, confirmation, queue.length])

  // Fill the message box without sending, so the user can change the example first
  const fillExample = (request) => {
    setMessage(request)
    textareaRef.current?.focus()
  }

  const send = (content) => {
    // The /new command (exact match, case-insensitive)
    if (content.toLowerCase() === '/new') onNewChat()
    else onSend(content)
  }

  return (
    <div className="flex flex-col h-full">
      {/* Messages */}
      <div className="flex-1 overflow-y-auto [scrollbar-gutter:stable_both-edges]">
        <div className="max-w-[760px] mx-auto px-6 pt-3 pb-8 flex flex-col gap-6">
          {messages.length + queue.length === 0 ? (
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
              {queue.map(({ id, content }) => (
                <div key={id} className="self-end max-w-[80%] flex items-start gap-1 py-1.5 pl-4 pr-1.5 rounded-2xl border border-dashed border-edge text-mute">
                  <p className="py-1 whitespace-pre-wrap [overflow-wrap:anywhere]">{UIStrings.NEXT_MESSAGE.replace('{message}', () => content)}</p>
                  <button onClick={() => onRemoveNext(id)} title={UIStrings.NEXT_REMOVE} aria-label={UIStrings.NEXT_REMOVE} className="btn-icon">
                    <X className="w-4 h-4" />
                  </button>
                </div>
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
        onSendMessage={send}
        onStop={isRunning ? onStop : undefined}
      />
    </div>
  )
}

export default ChatWindow
