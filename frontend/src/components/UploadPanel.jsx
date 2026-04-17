import React, { useState, useRef } from 'react'
import { Upload, RefreshCw, Database, ChevronDown, ChevronUp, RotateCcw } from 'lucide-react'
import { uploadSchwab, uploadFidelity, uploadRobinhood, loadMockData, resetAndReimport } from '../api'
import toast from 'react-hot-toast'

function UploadRow({ label, color, onUpload, accept = '.csv' }) {
  const ref = useRef(null)
  const [loading, setLoading] = useState(false)
  const [replace, setReplace] = useState(false)

  const handleFile = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setLoading(true)
    try {
      const res = await onUpload(file, replace)
      toast.success(`${res.message} (${res.holdings_added} new holdings)`)
      if (res.errors?.length) {
        res.errors.forEach(err => toast.error(err, { duration: 5000 }))
      }
    } catch (err) {
      toast.error(`${label} upload failed: ${err.response?.data?.detail || err.message}`)
    } finally {
      setLoading(false)
      e.target.value = ''
    }
  }

  return (
    <div className="flex items-center gap-3 p-3 bg-surface rounded-lg border border-surface-border">
      <div className={`w-2 h-8 rounded-full ${color}`} />
      <div className="flex-1">
        <div className="text-sm font-medium text-white">{label}</div>
        <div className="flex items-center gap-2 mt-1">
          <label className="flex items-center gap-1 text-xs text-neutral cursor-pointer select-none">
            <input
              type="checkbox"
              checked={replace}
              onChange={e => setReplace(e.target.checked)}
              className="w-3 h-3 rounded accent-brand"
            />
            Replace existing
          </label>
        </div>
      </div>
      <button
        onClick={() => ref.current?.click()}
        disabled={loading}
        className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-brand/20 hover:bg-brand/40 text-brand-light border border-brand/30 rounded-lg transition-colors disabled:opacity-50"
      >
        {loading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
        Upload CSV
      </button>
      <input ref={ref} type="file" accept={accept} onChange={handleFile} className="hidden" />
    </div>
  )
}

export default function UploadPanel({ onRefresh }) {
  const [open, setOpen] = useState(false)
  const [mockLoading, setMockLoading] = useState(false)
  const [reimportLoading, setReimportLoading] = useState(false)

  const handleMockData = async () => {
    setMockLoading(true)
    try {
      const res = await loadMockData()
      toast.success(res.message)
      onRefresh()
    } catch (err) {
      toast.error('Failed to load mock data')
    } finally {
      setMockLoading(false)
    }
  }

  const handleReimport = async () => {
    if (!window.confirm('This will clear all holdings and re-import from the CSV files on disk. Continue?')) return
    setReimportLoading(true)
    try {
      const res = await resetAndReimport()
      toast.success(res.message)
      onRefresh()
    } catch (err) {
      toast.error(`Re-import failed: ${err.response?.data?.detail || err.message}`)
    } finally {
      setReimportLoading(false)
    }
  }

  return (
    <div className="bg-surface-card border border-surface-border rounded-xl mb-6">
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between p-4 text-left"
      >
        <div className="flex items-center gap-2">
          <Upload className="w-4 h-4 text-neutral" />
          <span className="text-sm font-medium text-white">Import Holdings</span>
        </div>
        {open ? <ChevronUp className="w-4 h-4 text-neutral" /> : <ChevronDown className="w-4 h-4 text-neutral" />}
      </button>

      {open && (
        <div className="px-4 pb-4 space-y-2 border-t border-surface-border pt-4">
          <p className="text-xs text-neutral mb-3">
            Account type is auto-detected from the filename. Upload each Schwab account separately.
          </p>

          <UploadRow
            label="Charles Schwab (any account — type auto-detected from filename)"
            color="bg-blue-500"
            onUpload={(file, replace) => uploadSchwab(file, 'auto', replace).then(r => { onRefresh(); return r })}
          />
          <UploadRow
            label="Fidelity 401K"
            color="bg-green-500"
            onUpload={(file, replace) => uploadFidelity(file, replace).then(r => { onRefresh(); return r })}
          />
          <UploadRow
            label="Robinhood"
            color="bg-yellow-500"
            onUpload={(file, replace) => uploadRobinhood(file, replace).then(r => { onRefresh(); return r })}
          />

          <div className="pt-2 border-t border-surface-border flex gap-2 flex-wrap">
            <button
              onClick={handleReimport}
              disabled={reimportLoading}
              className="flex items-center gap-2 px-4 py-2 text-sm bg-brand/10 hover:bg-brand/20 border border-brand/30 rounded-lg text-brand-light hover:text-white transition-colors disabled:opacity-50"
            >
              {reimportLoading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <RotateCcw className="w-4 h-4" />}
              Reset &amp; Re-import from CSV files
            </button>
            <button
              onClick={handleMockData}
              disabled={mockLoading}
              className="flex items-center gap-2 px-4 py-2 text-sm bg-surface hover:bg-surface-hover border border-surface-border rounded-lg text-neutral hover:text-white transition-colors disabled:opacity-50"
            >
              {mockLoading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Database className="w-4 h-4" />}
              Load Mock Data
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
