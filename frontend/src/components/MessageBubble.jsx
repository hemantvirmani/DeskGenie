import { memo } from 'react'
import { LoaderCircle, TriangleAlert } from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import ConfirmationBox from './ConfirmationBox'
import { UIStrings } from '../uiStrings'

// Links open in the browser. Anything that is not a web or mail address stays text.
const Link = ({ href, children }) => /^(https?|mailto):/i.test(href ?? '')
  ? <a href={href} target="_blank" rel="noreferrer" className="link">{children}</a>
  : children

const COMPONENTS = {
  a: Link,
  // Loading a picture from the web could send private data to its address, so show a link instead
  img: ({ src, alt }) => <Link href={src}>{alt || src}</Link>,
  table: ({ children }) => <div className="table-box"><table>{children}</table></div>,
}

// memo: every new log entry draws the page again, but formatting all answers again would be slow
const MessageBubble = memo(function MessageBubble({ message }) {
  if (message.role === 'user') {
    return (
      <p className="self-end max-w-[80%] px-4 py-2.5 rounded-2xl bg-mine whitespace-pre-wrap [overflow-wrap:anywhere]">
        {message.content}
      </p>
    )
  }

  return (
    <article>
      {message.content && (
        <div className="answer">
          <Markdown remarkPlugins={[remarkGfm]} components={COMPONENTS}>{message.content}</Markdown>
        </div>
      )}
      {message.confirmation && (
        <ConfirmationBox key={message.confirmation.id} confirmation={message.confirmation} />
      )}
      {message.status === 'loading' && !message.confirmation && (
        <p role="status" className="flex items-center gap-2.5 text-mute">
          <LoaderCircle className="w-[18px] h-[18px] text-accent animate-spin" aria-hidden="true" />
          {UIStrings.PROCESSING_TEXT}
        </p>
      )}
      {message.status === 'interrupted' && (
        <p className="flex items-center gap-2.5 text-warn">
          <TriangleAlert className="w-[18px] h-[18px] flex-shrink-0" aria-hidden="true" />
          {UIStrings.INTERRUPTED_TEXT}
        </p>
      )}
    </article>
  )
})

export default MessageBubble
