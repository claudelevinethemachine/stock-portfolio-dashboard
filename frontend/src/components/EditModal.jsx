import React, { useState } from 'react'
import { X } from 'lucide-react'

export default function EditModal({ holding, onSave, onClose }) {
  const [costBasis, setCostBasis] = useState(holding?.cost_basis_total ?? '')
  const [shares, setShares] = useState(holding?.shares ?? '')

  if (!holding) return null

  const handleSave = () => {
    const update = {}
    const cb = parseFloat(costBasis)
    const sh = parseFloat(shares)
    if (!isNaN(cb) && cb > 0) update.cost_basis_total = cb
    if (!isNaN(sh) && sh > 0) update.shares = sh
    onSave(holding.id, update)
  }

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-surface-card border border-surface-border rounded-2xl w-full max-w-sm shadow-2xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between p-5 border-b border-surface-border">
          <div>
            <h2 className="text-base font-bold text-white">Edit Position</h2>
            <p className="text-sm text-neutral">{holding.ticker} · {holding.broker}</p>
          </div>
          <button onClick={onClose} className="text-neutral hover:text-white transition-colors">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div>
            <label className="block text-xs text-neutral uppercase tracking-wide mb-1">Shares</label>
            <input
              type="number"
              step="0.0001"
              value={shares}
              onChange={e => setShares(e.target.value)}
              className="w-full bg-surface border border-surface-border rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-brand"
            />
          </div>
          <div>
            <label className="block text-xs text-neutral uppercase tracking-wide mb-1">Total Cost Basis ($)</label>
            <input
              type="number"
              step="0.01"
              value={costBasis}
              onChange={e => setCostBasis(e.target.value)}
              className="w-full bg-surface border border-surface-border rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-brand"
              placeholder="Total amount invested"
            />
          </div>
          {shares && costBasis && !isNaN(parseFloat(shares)) && !isNaN(parseFloat(costBasis)) && (
            <p className="text-xs text-neutral">
              Cost per share: ${(parseFloat(costBasis) / parseFloat(shares)).toFixed(4)}
            </p>
          )}
        </div>

        <div className="flex gap-3 p-5 pt-0">
          <button
            onClick={onClose}
            className="flex-1 px-4 py-2 text-sm border border-surface-border rounded-lg text-neutral hover:text-white hover:border-neutral transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={handleSave}
            className="flex-1 px-4 py-2 text-sm bg-brand hover:bg-brand-dark rounded-lg text-white font-medium transition-colors"
          >
            Save
          </button>
        </div>
      </div>
    </div>
  )
}
