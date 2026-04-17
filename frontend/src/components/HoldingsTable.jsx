import React, { useState } from 'react'
import { Pencil, Trash2, ChevronUp, ChevronDown, TrendingUp } from 'lucide-react'
import clsx from 'clsx'

const fmt = (n, d = 2) => n == null ? '—' : n.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })
const fmtDollar = (n) => n == null ? '—' : (n >= 0 ? '+$' : '-$') + Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const fmtPct = (n) => n == null ? '—' : (n >= 0 ? '+' : '') + fmt(n) + '%'
const colorPct = (n) => n == null ? 'text-neutral' : n >= 0 ? 'text-gain' : 'text-loss'

const BROKER_COLORS = {
  Schwab: 'bg-blue-900 text-blue-300',
  Fidelity: 'bg-green-900 text-green-300',
  Robinhood: 'bg-yellow-900 text-yellow-300',
  Manual: 'bg-purple-900 text-purple-300',
}

const COST_METHOD_LABELS = {
  exact: { label: 'Exact', color: 'text-neutral' },
  fifo: { label: 'FIFO Est.', color: 'text-yellow-400' },
  average: { label: 'Avg Est.', color: 'text-yellow-400' },
  manual: { label: 'Manual', color: 'text-blue-400' },
  unknown: { label: 'Unknown', color: 'text-red-400' },
}

function ReturnCell({ dollar, pct }) {
  return (
    <div className="text-right">
      <div className={clsx('text-sm font-medium', colorPct(dollar))}>{fmtDollar(dollar)}</div>
      <div className={clsx('text-xs', colorPct(pct))}>{fmtPct(pct)}</div>
    </div>
  )
}

function SortHeader({ col, label, sortKey, onSort }) {
  const active = sortKey.key === col
  return (
    <th
      onClick={() => onSort(col)}
      className="px-3 py-3 text-right text-xs font-medium text-neutral uppercase tracking-wider cursor-pointer select-none hover:text-white whitespace-nowrap"
    >
      <span className="inline-flex items-center justify-end gap-1">
        {label}
        {active ? (
          sortKey.dir === 'asc' ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />
        ) : (
          <ChevronUp className="w-3 h-3 opacity-20" />
        )}
      </span>
    </th>
  )
}

export default function HoldingsTable({ holdings, loading, onEdit, onDelete, onSelectTicker }) {
  const [sortKey, setSortKey] = useState({ key: 'market_value', dir: 'desc' })

  const handleSort = (key) => {
    setSortKey(s => s.key === key ? { key, dir: s.dir === 'asc' ? 'desc' : 'asc' } : { key, dir: 'desc' })
  }

  const sorted = [...(holdings || [])].sort((a, b) => {
    const va = a[sortKey.key] ?? -Infinity
    const vb = b[sortKey.key] ?? -Infinity
    return sortKey.dir === 'asc' ? (va > vb ? 1 : -1) : (va < vb ? 1 : -1)
  })

  if (loading) {
    return (
      <div className="bg-surface-card border border-surface-border rounded-xl overflow-hidden mb-6">
        <div className="p-4 space-y-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-8 bg-surface-hover rounded animate-pulse" />
          ))}
        </div>
      </div>
    )
  }

  return (
    <div className="bg-surface-card border border-surface-border rounded-xl overflow-hidden mb-6">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-surface-border">
              <th className="px-3 py-3 text-left text-xs font-medium text-neutral uppercase tracking-wider sticky left-0 bg-surface-card">Ticker</th>
              <th className="px-3 py-3 text-left text-xs font-medium text-neutral uppercase tracking-wider">Broker</th>
              <th className="px-3 py-3 text-left text-xs font-medium text-neutral uppercase tracking-wider whitespace-nowrap">Account</th>
              <SortHeader col="shares" label="Shares" sortKey={sortKey} onSort={handleSort} />
              <SortHeader col="current_price" label="Price" sortKey={sortKey} onSort={handleSort} />
              <SortHeader col="market_value" label="Mkt Value" sortKey={sortKey} onSort={handleSort} />
              <SortHeader col="cost_basis_total" label="Cost Basis" sortKey={sortKey} onSort={handleSort} />
              <SortHeader col="total_return_dollar" label="Total Return" sortKey={sortKey} onSort={handleSort} />
              <SortHeader col="day_return_dollar" label="24h" sortKey={sortKey} onSort={handleSort} />
              <SortHeader col="week_return_pct" label="7D" sortKey={sortKey} onSort={handleSort} />
              <SortHeader col="ytd_return_pct" label="YTD" sortKey={sortKey} onSort={handleSort} />
              <SortHeader col="one_year_return_pct" label="1Y" sortKey={sortKey} onSort={handleSort} />
              <SortHeader col="five_year_return_pct" label="5Y" sortKey={sortKey} onSort={handleSort} />
              <th className="px-3 py-3 text-right text-xs font-medium text-neutral uppercase tracking-wider">Wt%</th>
              <th className="px-3 py-3 text-right text-xs font-medium text-neutral uppercase tracking-wider">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-surface-border">
            {sorted.length === 0 ? (
              <tr>
                <td colSpan={15} className="px-3 py-8 text-center text-neutral">
                  No holdings found. Upload a CSV or load mock data.
                </td>
              </tr>
            ) : sorted.map((h) => {
              const methodMeta = COST_METHOD_LABELS[h.cost_basis_method] || COST_METHOD_LABELS.unknown
              return (
                <tr key={h.id} className="holding-row transition-colors">
                  {/* Ticker */}
                  <td className="px-3 py-2.5 sticky left-0 bg-surface-card holding-row">
                    <button
                      onClick={() => onSelectTicker(h.ticker)}
                      className="font-bold text-brand-light hover:text-white transition-colors flex items-center gap-1"
                    >
                      {h.ticker}
                      <TrendingUp className="w-3 h-3 opacity-60" />
                    </button>
                    {h.name && <div className="text-xs text-neutral truncate max-w-[120px]">{h.name}</div>}
                  </td>

                  {/* Broker */}
                  <td className="px-3 py-2.5">
                    <span className={clsx('text-xs font-medium px-2 py-0.5 rounded-full', BROKER_COLORS[h.broker] || 'bg-gray-800 text-gray-300')}>
                      {h.broker}
                    </span>
                  </td>

                  {/* Account */}
                  <td className="px-3 py-2.5 text-xs text-neutral">{h.account_type}</td>

                  {/* Shares */}
                  <td className="px-3 py-2.5 text-right text-white">{fmt(h.shares, 4)}</td>

                  {/* Current Price */}
                  <td className="px-3 py-2.5 text-right text-white">${fmt(h.current_price)}</td>

                  {/* Market Value */}
                  <td className="px-3 py-2.5 text-right font-medium text-white">${fmt(h.market_value)}</td>

                  {/* Cost Basis */}
                  <td className="px-3 py-2.5 text-right">
                    <div className="text-white">{h.cost_basis_total ? `$${fmt(h.cost_basis_total)}` : '—'}</div>
                    <div className={clsx('text-xs', methodMeta.color)}>{methodMeta.label}</div>
                  </td>

                  {/* Total Return */}
                  <td className="px-3 py-2.5">
                    <ReturnCell dollar={h.total_return_dollar} pct={h.total_return_pct} />
                  </td>

                  {/* 24h */}
                  <td className="px-3 py-2.5">
                    <ReturnCell dollar={h.day_return_dollar} pct={h.day_return_pct} />
                  </td>

                  {/* 7D pct only */}
                  <td className={clsx('px-3 py-2.5 text-right text-sm font-medium', colorPct(h.week_return_pct))}>
                    {fmtPct(h.week_return_pct)}
                  </td>

                  {/* YTD */}
                  <td className={clsx('px-3 py-2.5 text-right text-sm font-medium', colorPct(h.ytd_return_pct))}>
                    {fmtPct(h.ytd_return_pct)}
                  </td>

                  {/* 1Y */}
                  <td className={clsx('px-3 py-2.5 text-right text-sm font-medium', colorPct(h.one_year_return_pct))}>
                    {fmtPct(h.one_year_return_pct)}
                  </td>

                  {/* 5Y */}
                  <td className={clsx('px-3 py-2.5 text-right text-sm font-medium', colorPct(h.five_year_return_pct))}>
                    {fmtPct(h.five_year_return_pct)}
                  </td>

                  {/* Weight */}
                  <td className="px-3 py-2.5 text-right text-neutral text-xs">{h.weight_pct != null ? fmt(h.weight_pct) + '%' : '—'}</td>

                  {/* Actions */}
                  <td className="px-3 py-2.5 text-right">
                    <div className="flex items-center justify-end gap-2">
                      <button
                        onClick={() => onEdit(h)}
                        className="text-neutral hover:text-brand transition-colors"
                        title="Edit cost basis"
                      >
                        <Pencil className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={() => onDelete(h.id)}
                        className="text-neutral hover:text-loss transition-colors"
                        title="Remove holding"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
