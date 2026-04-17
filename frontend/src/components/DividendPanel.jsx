import React, { useState, useEffect } from 'react'
import { DollarSign, ChevronDown, ChevronUp } from 'lucide-react'
import { getDividendSummary } from '../api'
import clsx from 'clsx'

const fmt = (n, d = 2) => n == null ? '—' : n.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })

export default function DividendPanel({ broker, accountType, refresh }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [open, setOpen] = useState(false)

  useEffect(() => {
    if (!open) return
    setLoading(true)
    getDividendSummary(broker, accountType)
      .then(setData)
      .catch(() => setData(null))
      .finally(() => setLoading(false))
  }, [open, broker, accountType, refresh])

  // Filter to only payers
  const payers = (data?.holdings || []).filter(h => h.annual_income > 0)
  const nonPayers = (data?.holdings || []).filter(h => h.annual_income === 0)

  return (
    <div className="bg-surface-card border border-surface-border rounded-xl mb-6">
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between p-4 text-left"
      >
        <div className="flex items-center gap-3">
          <DollarSign className="w-4 h-4 text-gain" />
          <span className="text-sm font-medium text-white">Dividend Income</span>
          {data && (
            <span className="text-sm text-gain font-medium">
              ${fmt(data.total_annual_income)} / yr
            </span>
          )}
        </div>
        <div className="flex items-center gap-3">
          {data && (
            <div className="hidden sm:flex gap-4 text-xs text-neutral">
              <span>Yield on cost: <span className="text-white font-medium">{fmt(data.yield_on_cost)}%</span></span>
              <span>Yield on value: <span className="text-white font-medium">{fmt(data.yield_on_value)}%</span></span>
            </div>
          )}
          {open ? <ChevronUp className="w-4 h-4 text-neutral" /> : <ChevronDown className="w-4 h-4 text-neutral" />}
        </div>
      </button>

      {open && (
        <div className="px-4 pb-4 border-t border-surface-border pt-4">
          {loading ? (
            <div className="text-center text-neutral text-sm py-6 animate-pulse">Loading dividend data…</div>
          ) : !data ? (
            <div className="text-center text-neutral text-sm py-6">No data</div>
          ) : (
            <>
              {/* Summary strip */}
              <div className="grid grid-cols-3 gap-3 mb-4">
                <div className="bg-surface rounded-lg p-3 text-center">
                  <div className="text-xs text-neutral uppercase tracking-wide mb-1">Annual Income</div>
                  <div className="text-lg font-bold text-gain">${fmt(data.total_annual_income)}</div>
                  <div className="text-xs text-neutral">${fmt(data.total_annual_income / 12)} / mo</div>
                </div>
                <div className="bg-surface rounded-lg p-3 text-center">
                  <div className="text-xs text-neutral uppercase tracking-wide mb-1">Yield on Cost</div>
                  <div className="text-lg font-bold text-white">{fmt(data.yield_on_cost)}%</div>
                  <div className="text-xs text-neutral">vs what you paid</div>
                </div>
                <div className="bg-surface rounded-lg p-3 text-center">
                  <div className="text-xs text-neutral uppercase tracking-wide mb-1">Yield on Value</div>
                  <div className="text-lg font-bold text-white">{fmt(data.yield_on_value)}%</div>
                  <div className="text-xs text-neutral">on current prices</div>
                </div>
              </div>

              {/* Dividend payers table */}
              {payers.length > 0 && (
                <>
                  <div className="text-xs text-neutral uppercase tracking-wide mb-2">Dividend Payers ({payers.length})</div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-surface-border">
                          <th className="pb-2 text-left text-xs text-neutral font-medium">Ticker</th>
                          <th className="pb-2 text-right text-xs text-neutral font-medium">Shares</th>
                          <th className="pb-2 text-right text-xs text-neutral font-medium">Div/Share</th>
                          <th className="pb-2 text-right text-xs text-neutral font-medium">Ann. Income</th>
                          <th className="pb-2 text-right text-xs text-neutral font-medium">Fwd Yield</th>
                          <th className="pb-2 text-right text-xs text-neutral font-medium">Yield on Cost</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-surface-border">
                        {payers.map(h => (
                          <tr key={h.id} className="holding-row">
                            <td className="py-2 font-medium text-brand-light">{h.ticker}</td>
                            <td className="py-2 text-right text-neutral text-xs">{fmt(h.shares, 3)}</td>
                            <td className="py-2 text-right text-neutral">${fmt(h.annual_div_per_share, 4)}</td>
                            <td className="py-2 text-right text-gain font-medium">${fmt(h.annual_income)}</td>
                            <td className="py-2 text-right text-white">{fmt(h.forward_yield_pct)}%</td>
                            <td className={clsx('py-2 text-right font-medium', h.yield_on_cost_pct > h.forward_yield_pct ? 'text-gain' : 'text-neutral')}>
                              {fmt(h.yield_on_cost_pct)}%
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}

              {/* Non-payers callout */}
              {nonPayers.length > 0 && (
                <div className="mt-3 text-xs text-neutral">
                  {nonPayers.length} position{nonPayers.length > 1 ? 's' : ''} pay no dividend:{' '}
                  {nonPayers.map(h => h.ticker).join(', ')}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
