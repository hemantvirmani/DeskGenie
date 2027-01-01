import { useState } from 'react'
import { api } from '../api'
import { UIStrings } from '../uiStrings'

function ConfirmationBox({ confirmation }) {
  const [sending, setSending] = useState(false)
  const [failed, setFailed] = useState(false)

  const sendAnswer = async (approved) => {
    setSending(true)
    setFailed(false)
    try {
      await api.answer_question(confirmation.taskId, confirmation.id, approved)
    } catch {
      setSending(false)
      setFailed(true)
    }
  }

  return (
    <div className="p-4 rounded-[14px] bg-ask">
      <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{confirmation.question}</p>
      <div className="flex gap-2 mt-3.5">
        <button
          onClick={() => sendAnswer(true)}
          disabled={sending}
          className="btn btn-main"
        >
          {UIStrings.CONFIRM_YES}
        </button>
        <button
          onClick={() => sendAnswer(false)}
          disabled={sending}
          className="btn btn-line !border-edge"
        >
          {UIStrings.CONFIRM_NO}
        </button>
      </div>
      {failed && <p className="mt-2 text-sm text-warn">{UIStrings.CONFIRM_FAILED}</p>}
    </div>
  )
}

export default ConfirmationBox
