import { createRoot } from 'react-dom/client'
import { AdminApp } from './admin/AdminApp'
import './admin/admin.css'

const rootElement = document.getElementById('admin-root')
if (!rootElement) {
  throw new Error('missing #admin-root')
}

createRoot(rootElement).render(<AdminApp />)
