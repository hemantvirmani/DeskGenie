import { useState } from 'react'
import { UIStrings } from '../uiStrings'

function ConfirmationBox({ confirmation }) {
  const [sending, setSending] = useState(false)
  const [failed, setFailed] = useState(false)

  const sendAnswer = async (approved) => {
    setSending(true)
    setFailed(false)
    try {
      const response = await fetch(`/api/task/${confirmation.taskId}/confirm`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: confirmation.id, approved })
      })
      if (!response.ok) throw new Error(response.statusText)
    } catch {
      setSending(false)
      setFailed(true)
    }
  }

  return (
    <div>
      <p className="whitespace-pre-wrap break-all">{confirmation.question}</p>
      <div className="flex gap-3 mt-3">
        <button
          onClick={() => sendAnswer(true)}
          disabled={sending}
          className="px-4 py-2 rounded-lg font-medium bg-red-600 hover:bg-red-500 text-white disabled:opacity-50"
        >
          {UIStrings.CONFIRM_YES}
        </button>
        <button
          onClick={() => sendAnswer(false)}
          disabled={sending}
          className="px-4 py-2 rounded-lg font-medium bg-slate-600 hover:bg-slate-500 text-white disabled:opacity-50"
        >
          {UIStrings.CONFIRM_NO}
        </button>
      </div>
      {failed && <p className="mt-2 text-sm text-red-400">{UIStrings.CONFIRM_FAILED}</p>}
    </div>
  )
}

export default ConfirmationBox
