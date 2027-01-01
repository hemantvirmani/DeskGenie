import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import { setSavedAppearance } from './appearance'
import './index.css'

setSavedAppearance()

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
