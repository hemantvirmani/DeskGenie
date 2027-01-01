import { memo, useState } from 'react'
import { ChevronRight, ExternalLink, LoaderCircle, TriangleAlert } from 'lucide-react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import ConfirmationBox from './ConfirmationBox'
import { api } from '../api'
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

function Steps({ steps }) {
  const [open, setOpen] = useState(false)
  const showLabel = steps.length === 1 ? UIStrings.STEP_SHOW : UIStrings.STEPS_SHOW.replace('{count}', steps.length)
  return (
    <div className="mt-2 text-sm text-mute">
      <button onClick={() => setOpen(!open)} aria-expanded={open} className="flex items-center gap-1 -ml-1 pr-1 rounded hover:text-ink">
        <ChevronRight className={`w-4 h-4 transition-transform ${open ? 'rotate-90' : ''}`} aria-hidden="true" />
        {open ? UIStrings.STEPS_HIDE : showLabel}
      </button>
      {open && (
        <ol className="mt-1.5 ml-[7px] pl-4 border-l border-line space-y-1">
          {steps.map(({ name, about }, index) => (
            <li key={index} className="[overflow-wrap:anywhere]">
              <span className="text-ink">{name}</span>{about && ` · ${about}`}
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

// Buttons for the files and folders that an answer names
function OpenButtons({ paths }) {
  const [problem, setProblem] = useState('')
  const open = (path) => api.open_item(path).then(() => setProblem(''), err => setProblem(err.message))
  return (
    <div className="mt-3">
      <div className="flex flex-wrap gap-2">
        {paths.map(path => (
          <button key={path} onClick={() => open(path)} title={path} className="btn btn-line max-w-full inline-flex items-center gap-2">
            <ExternalLink className="w-3.5 h-3.5 flex-shrink-0 text-accent" aria-hidden="true" />
            <span className="truncate leading-normal">{UIStrings.OPEN_ITEM.replace('{name}', () => path.split(/[\\/]/).filter(Boolean).at(-1))}</span>
          </button>
        ))}
      </div>
      {problem && <p role="alert" className="mt-2 text-sm text-warn">{problem}</p>}
    </div>
  )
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
          {message.steps?.at(-1)?.name ?? UIStrings.PROCESSING_TEXT}…
        </p>
      )}
      {message.status === 'stopped' && <p className="text-mute">{UIStrings.STOPPED_TEXT}</p>}
      {message.status === 'interrupted' && (
        <p className="flex items-center gap-2.5 text-warn">
          <TriangleAlert className="w-[18px] h-[18px] flex-shrink-0" aria-hidden="true" />
          {UIStrings.INTERRUPTED_TEXT}
        </p>
      )}
      {message.paths?.length > 0 && <OpenButtons paths={message.paths} />}
      {message.steps?.length > 0 && <Steps steps={message.steps} />}
    </article>
  )
})

export default MessageBubble
