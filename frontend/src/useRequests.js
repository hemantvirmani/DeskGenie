import { useEffect, useRef, useState } from 'react'
import { api, newTaskId, sendMessage } from './api'
import { Logger } from './consoleStrings'
import { LogStrings, formatLog } from './logStrings'

const MAX_NAME_LENGTH = 48

// The first words of a message, as the name of its chat
const nameFrom = (message) => {
  const text = message.replace(/\s+/g, ' ').trim()
  if (text.length <= MAX_NAME_LENGTH) return text
  return text.slice(0, MAX_NAME_LENGTH).replace(/[.,;:]*\s\S*$/, '') + '…'
}

// Sends messages to DeskGenie one at a time. Until it is their turn they wait in "queue", also those of other chats.
export const useRequests = ({ updateGroup, saveGroup }) => {
  const [queue, setQueue] = useState([])
  const [running, setRunning] = useState(null)
  const stoppedTaskId = useRef(null)

  const run = async ({ id: taskId, groupId, content }) => {
    const updateLast = (change) => updateGroup(groupId, ({ messages }) => ({
      messages: [...messages.slice(0, -1), { ...messages.at(-1), ...change(messages.at(-1)) }],
      updatedAt: Date.now()
    }))
    const addLog = (message, type = 'info') => updateGroup(groupId, ({ logs }) => ({
      logs: [...logs, { timestamp: new Date().toLocaleTimeString(), message, type }]
    }))
    const showEvent = ({ log, question }) => {
      if (!log) {
        // A tool started or stopped waiting for a yes or no
        updateLast(() => ({ confirmation: question ? { ...question, taskId } : undefined }))
        return
      }
      addLog(log.message, log.level === 'debug' ? 'info' : log.level)
      if (log.step) updateLast(({ steps }) => ({ steps: [...steps, log.step] }))
    }

    // DeskGenie reads the earlier messages of the chat from the disk
    await saveGroup(groupId)
    updateGroup(groupId, ({ messages }) => ({
      messages: [...messages, { role: 'user', content }, { role: 'assistant', content: '', status: 'loading', steps: [] }],
      updatedAt: Date.now()
    }))
    addLog(LogStrings.LOG_SEPARATOR)
    addLog(formatLog(LogStrings.CHAT_PREFIX, { preview: content.slice(0, 50) + (content.length > 50 ? '...' : '') }), 'question')

    const finish = (values) => updateLast(() => ({ status: undefined, confirmation: undefined, ...values }))
    try {
      const result = stoppedTaskId.current === taskId ? null : await sendMessage(taskId, content, groupId, showEvent)
      if (result) finish({ content: result.answer || LogStrings.NO_RESPONSE, paths: result.paths })
      else finish({ status: 'stopped' })
    } catch (error) {
      const text = formatLog(LogStrings.ERROR_PREFIX, { error: error.message })
      addLog(text, 'error')
      finish({ content: text })
    }
  }

  useEffect(() => {
    if (running || !queue.length) return
    const [next, ...others] = queue
    setQueue(others)
    setRunning(next)
    run(next).finally(() => setRunning(null))
  }, [queue, running]) // "run" only uses functions that read the latest state

  const stop = async () => {
    stoppedTaskId.current = running.id
    try {
      await api.stop_message(running.id)
    } catch (err) {
      Logger.error('STOP_FAILED', { error: err.message })
    }
  }

  return {
    queue,
    runningGroupId: running?.groupId,
    send: (groupId, content) => {
      updateGroup(groupId, ({ hasNoName, name }) => ({ name: hasNoName ? nameFrom(content) : name, hasNoName: false }))
      setQueue(prev => [...prev, { id: newTaskId(), groupId, content }])
    },
    remove: (id) => setQueue(prev => prev.filter(item => item.id !== id)),
    stop,
    // Forgets everything of a chat that is deleted
    cancel: (groupId) => {
      setQueue(prev => prev.filter(item => item.groupId !== groupId))
      if (running?.groupId === groupId) stop()
    }
  }
}
