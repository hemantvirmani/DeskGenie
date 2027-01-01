import { useEffect } from 'react'
import { ArrowUp, Square } from 'lucide-react'
import { UIStrings } from '../uiStrings'

function ChatInput({ message, setMessage, textareaRef, onSendMessage, onStop }) {
  const handleSubmit = (e) => {
    e.preventDefault()
    if (message.trim()) {
      onSendMessage(message.trim())
      setMessage('')
    }
  }

  const handleKeyDown = (e) => {
    // Submit on Enter, new line on Shift+Enter
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSubmit(e)
    }
  }

  // Auto-resize textarea based on content
  useEffect(() => {
    const textarea = textareaRef.current
    if (textarea) {
      textarea.style.height = 'auto'
      textarea.style.height = Math.min(textarea.scrollHeight, 150) + 'px'
    }
  }, [message, textareaRef])

  return (
    <form onSubmit={handleSubmit} className="flex-shrink-0 w-full max-w-[760px] mx-auto px-6 pb-5">
      <div className="flex gap-1.5 items-end py-2.5 pr-2.5 pl-[18px] rounded-[20px] bg-box border border-edge shadow-[0_2px_12px_#0000000d] transition-colors focus-within:border-off">
        <textarea
          ref={textareaRef}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={UIStrings.INPUT_PLACEHOLDER}
          aria-label={UIStrings.INPUT_LABEL}
          rows={1}
          className="flex-1 min-w-0 py-[5px] leading-[22px] bg-transparent placeholder:text-mute placeholder:whitespace-nowrap focus-visible:outline-none resize-none overflow-x-hidden overflow-y-auto"
        />
        {onStop && (
          <button
            type="button"
            onClick={onStop}
            title={UIStrings.STOP}
            aria-label={UIStrings.STOP}
            className="btn-icon !rounded-full border border-edge !text-ink"
          >
            <Square className="w-3 h-3" fill="currentColor" />
          </button>
        )}
        {(!onStop || message.trim()) && (
          <button
            type="submit"
            disabled={!message.trim()}
            title={onStop ? UIStrings.SEND_NEXT : UIStrings.SEND}
            aria-label={onStop ? UIStrings.SEND_NEXT : UIStrings.SEND}
            className="btn-icon !rounded-full !bg-accent !text-on-accent hover:brightness-110 disabled:opacity-40 disabled:pointer-events-none"
          >
            <ArrowUp className="w-[18px] h-[18px]" />
          </button>
        )}
      </div>
    </form>
  )
}

export default ChatInput
