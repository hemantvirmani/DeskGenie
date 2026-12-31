import { useState, useEffect, useRef, useCallback } from 'react'
import { PanelLeft, ScrollText, Settings2, X } from 'lucide-react'
import ChatWindow from './components/ChatWindow'
import ChatGroupList from './components/ChatGroupList'
import Logo from './components/Logo'
import Settings from './components/Settings'
import { api } from './api'
import { UIStrings } from './uiStrings'
import { Logger } from './consoleStrings'

const UNREAD_CHECK_MS = 30000

// Helper functions for chat groups
const generateGroupId = () => {
  return `group_${Date.now()}_${Math.random().toString(36).slice(2, 11)}`
}

const generateGroupName = () => {
  return `Chat - ${new Date().toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    hour12: true
  })}`
}

function App() {
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [showLogsPanel, setShowLogsPanel] = useState(false)
  const [showSettings, setShowSettings] = useState(false)
  const [problem, setProblem] = useState('')
  const [chatGroups, setChatGroups] = useState([])
  const [activeGroupId, setActiveGroupId] = useState(null)
  const [isLoaded, setIsLoaded] = useState(false)
  const logsEndRef = useRef(null)
  const saveTimeoutRef = useRef(null)

  // Get active group's data
  const activeGroup = chatGroups.find(g => g.id === activeGroupId)
  const messages = activeGroup?.messages ?? []
  const logs = activeGroup?.logs ?? []

  // Auto-scroll logs panel when new logs arrive
  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs, showLogsPanel])

  // Load chats from API on mount
  useEffect(() => {
    const loadChats = async () => {
      try {
        const chats = await api.list_chats()

        if (chats.length > 0) {
          // Mark any messages stuck in 'loading' as 'interrupted' (the app was closed mid-request)
          const sanitized = chats.map(chat => ({
            ...chat,
            messages: chat.messages.map(msg =>
              msg.status === 'loading' ? { ...msg, status: 'interrupted', confirmation: undefined } : msg
            )
          }))
          setChatGroups(sanitized)
          setActiveGroupId((sanitized.find(chat => !chat.unread) ?? sanitized[0]).id)
        } else {
          // No saved chats, create a default one
          const newGroup = {
            id: generateGroupId(),
            name: generateGroupName(),
            messages: [],
            logs: [],
            createdAt: Date.now(),
            updatedAt: Date.now()
          }
          setChatGroups([newGroup])
          setActiveGroupId(newGroup.id)
          // Save the new default group
          saveChat(newGroup)
        }
      } catch (err) {
        Logger.error('CHAT_LOAD_FAILED', { error: err.message })
        // Create default group on error
        const newGroup = {
          id: generateGroupId(),
          name: generateGroupName(),
          messages: [],
          logs: [],
          createdAt: Date.now(),
          updatedAt: Date.now()
        }
        setChatGroups([newGroup])
        setActiveGroupId(newGroup.id)
      }
      setIsLoaded(true)
    }

    loadChats()
  }, [])

  // Add reminders and the results of scheduled tasks that came since the last check
  useEffect(() => {
    if (!isLoaded) return
    const addUnread = async () => {
      try {
        const chats = await api.list_unread_chats()
        setChatGroups(prev => {
          const added = chats.filter(chat => !prev.some(group => group.id === chat.id))
          return added.length ? [...added, ...prev] : prev
        })
      } catch (err) {
        Logger.error('CHAT_LOAD_FAILED', { error: err.message })
      }
    }
    const timer = setInterval(addUnread, UNREAD_CHECK_MS)
    // A click on a notification opens the window, so its chat should be there at once
    window.addEventListener('focus', addUnread)
    document.addEventListener('visibilitychange', addUnread)
    return () => {
      clearInterval(timer)
      window.removeEventListener('focus', addUnread)
      document.removeEventListener('visibilitychange', addUnread)
    }
  }, [isLoaded])

  // Save chat to API
  const saveChat = useCallback(async (chat) => {
    try {
      await api.save_chat(chat)
    } catch (err) {
      Logger.error('CHAT_SAVE_FAILED', { error: err.message })
    }
  }, [])

  // Delete chat from API
  const deleteChatFromAPI = useCallback(async (chatId) => {
    try {
      await api.delete_chat(chatId)
    } catch (err) {
      Logger.error('CHAT_DELETE_FAILED', { error: err.message })
    }
  }, [])

  // Auto-save active chat when it changes (debounced)
  useEffect(() => {
    if (!isLoaded || !activeGroup) return

    // Clear previous timeout
    if (saveTimeoutRef.current) {
      clearTimeout(saveTimeoutRef.current)
    }

    // Debounce save by 1 second
    saveTimeoutRef.current = setTimeout(() => {
      saveChat(activeGroup)
    }, 1000)

    return () => {
      if (saveTimeoutRef.current) {
        clearTimeout(saveTimeoutRef.current)
      }
    }
  }, [activeGroup, isLoaded, saveChat])

  // Chat group management functions
  const createChatGroup = () => {
    const newGroup = {
      id: generateGroupId(),
      name: generateGroupName(),
      messages: [],
      logs: [],
      createdAt: Date.now(),
      updatedAt: Date.now()
    }
    setChatGroups(prev => [newGroup, ...prev])
    setActiveGroupId(newGroup.id)
    setShowSettings(false)
    saveChat(newGroup)
    return newGroup.id
  }

  const renameChatGroup = (groupId, newName) => {
    setChatGroups(prev => prev.map(group => {
      if (group.id === groupId) {
        const updated = { ...group, name: newName.trim() || group.name, updatedAt: Date.now() }
        saveChat(updated)
        return updated
      }
      return group
    }))
  }

  const deleteChatGroup = (groupId) => {
    // Delete from API
    deleteChatFromAPI(groupId)

    setChatGroups(prev => {
      const filtered = prev.filter(g => g.id !== groupId)

      // If deleting active group, switch to another
      if (groupId === activeGroupId) {
        if (filtered.length > 0) {
          setActiveGroupId(filtered[0].id)
        } else {
          // Create a new default group if none left
          const newGroup = {
            id: generateGroupId(),
            name: generateGroupName(),
            messages: [],
            logs: [],
            createdAt: Date.now(),
            updatedAt: Date.now()
          }
          setActiveGroupId(newGroup.id)
          saveChat(newGroup)
          return [newGroup]
        }
      }
      return filtered
    })
  }

  const switchToGroup = (groupId) => {
    setShowSettings(false)
    setActiveGroupId(groupId)
    const group = chatGroups.find(g => g.id === groupId)
    if (group?.unread) {
      const read = { ...group, unread: false }
      setChatGroups(prev => prev.map(g => g.id === groupId ? read : g))
      saveChat(read)
    }
  }

  // Message management for active group
  const addMessage = (message) => {
    setChatGroups(prev => prev.map(group =>
      group.id === activeGroupId
        ? {
            ...group,
            messages: [...group.messages, message],
            updatedAt: Date.now()
          }
        : group
    ))
  }

  const updateLastMessage = (updatedMessage) => {
    setChatGroups(prev => prev.map(group =>
      group.id === activeGroupId
        ? {
            ...group,
            messages: [
              ...group.messages.slice(0, -1),
              updatedMessage
            ],
            updatedAt: Date.now()
          }
        : group
    ))
  }

  // Log management for active group
  const addLog = (message, type = 'info') => {
    const timestamp = new Date().toLocaleTimeString()
    setChatGroups(prev => prev.map(group =>
      group.id === activeGroupId
        ? {
            ...group,
            logs: [...group.logs, { timestamp, message, type }]
          }
        : group
    ))
  }

  const clearLogs = () => {
    setChatGroups(prev => prev.map(group =>
      group.id === activeGroupId
        ? { ...group, logs: [], updatedAt: Date.now() }
        : group
    ))
  }

  // Bold the label before the first ":" in a log message
  const renderLogMessage = (message) => {
    const colonIdx = message.indexOf(':')
    if (colonIdx > 0 && colonIdx < message.length - 1) {
      return (
        <>
          <span className="font-bold">{message.slice(0, colonIdx)}</span>
          {message.slice(colonIdx)}
        </>
      )
    }
    return message
  }

  const sidebarButton = (
    <button
      onClick={() => setSidebarOpen(!sidebarOpen)}
      title={sidebarOpen ? UIStrings.HIDE_CHATS : UIStrings.SHOW_CHATS}
      aria-label={sidebarOpen ? UIStrings.HIDE_CHATS : UIStrings.SHOW_CHATS}
      className="btn-icon"
    >
      <PanelLeft className="w-[18px] h-[18px]" strokeWidth={1.5} />
    </button>
  )

  return (
    <div className="flex h-screen bg-page text-ink text-[15px] leading-[1.55]">
      {/* Sidebar */}
      {sidebarOpen && (
        <aside className="w-64 flex-shrink-0 flex flex-col px-2 py-2.5 bg-side">
          <div className="flex items-center justify-between pl-2.5 pb-2.5">
            <h1 className="flex items-center gap-2 font-semibold">
              <Logo />
              {UIStrings.APP_TITLE}
            </h1>
            {sidebarButton}
          </div>

          <ChatGroupList
            groups={chatGroups}
            activeGroupId={showSettings ? null : activeGroupId}
            onSelectGroup={switchToGroup}
            onNewGroup={createChatGroup}
            onRenameGroup={renameChatGroup}
            onDeleteGroup={deleteChatGroup}
          />

          <button
            onClick={() => setShowSettings(true)}
            aria-current={showSettings ? 'page' : undefined}
            className={`item mt-2 ${showSettings ? 'bg-soft' : ''}`}
          >
            <Settings2 className="w-[18px] h-[18px]" strokeWidth={1.5} />
            {UIStrings.SETTINGS_TITLE}
          </button>
        </aside>
      )}

      {/* Main Content */}
      <div className="flex flex-col flex-1 min-w-0">
        <header className="flex-shrink-0 h-[52px] px-4 flex items-center gap-2">
          {!sidebarOpen && sidebarButton}
          <h2 className="flex-1 text-sm font-medium truncate">
            {showSettings ? UIStrings.SETTINGS_TITLE : activeGroup?.name}
          </h2>
          {!showSettings && (
            <button
              onClick={() => setShowLogsPanel(!showLogsPanel)}
              title={UIStrings.LOGS_TITLE}
              aria-label={UIStrings.LOGS_TITLE}
              aria-expanded={showLogsPanel}
              className={`btn-icon ${showLogsPanel ? 'bg-soft text-ink' : ''}`}
            >
              <ScrollText className="w-[18px] h-[18px]" strokeWidth={1.5} />
            </button>
          )}
        </header>

        {problem && (
          <div role="alert" className="flex items-start gap-2 mx-4 mb-3 py-1 pl-3 pr-1 rounded-lg border border-warn text-sm text-warn">
            <p className="flex-1 py-1 [overflow-wrap:anywhere]">{problem}</p>
            <button onClick={() => setProblem('')} aria-label={UIStrings.CLOSE} title={UIStrings.CLOSE} className="btn-icon">
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        {showSettings && <main className="flex-1 min-h-0"><Settings onError={setProblem} /></main>}

        {/* Chat + Optional Logs Panel. Settings only hide them, since a request may be running. */}
        <main className={showSettings ? 'hidden' : 'flex-1 min-h-0 flex'}>
          <div className="flex-1 min-w-0">
            <ChatWindow
              messages={messages}
              addMessage={addMessage}
              updateLastMessage={updateLastMessage}
              addLog={addLog}
              onNewChat={createChatGroup}
              activeGroupId={activeGroupId}
            />
          </div>

          {/* Logs Panel */}
          {showLogsPanel && (
            <div className="w-96 max-w-[45%] flex flex-col border-l border-line">
              <div className="flex items-center justify-between pl-4 pr-2 py-1">
                <h3 className="text-sm font-medium">{UIStrings.LOGS_SUBTITLE}</h3>
                <button onClick={clearLogs} title={UIStrings.CLEAR_LOGS_TOOLTIP} className="btn btn-quiet">
                  {UIStrings.CLEAR_LOGS}
                </button>
              </div>

              <div className="flex-1 overflow-y-auto px-4 pb-4 font-mono text-xs [overflow-wrap:anywhere]">
                {logs.length === 0 ? (
                  <p className="mt-8 text-center text-mute">
                    {UIStrings.LOGS_PLACEHOLDER}
                  </p>
                ) : (
                  <div className="space-y-1">
                    {logs.map((log, index) => (
                      <div
                        key={index}
                        className={log.type === 'question' ? 'text-accent' : log.type === 'error' ? 'text-warn' : ''}
                      >
                        <span className="text-mute">[{log.timestamp}]</span>{' '}
                        {renderLogMessage(log.message)}
                      </div>
                    ))}
                    <div ref={logsEndRef} />
                  </div>
                )}
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  )
}

export default App
