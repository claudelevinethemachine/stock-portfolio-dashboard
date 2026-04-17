import React from 'react'
import { TrendingUp, TrendingDown, DollarSign, BarChart2 } from 'lucide-react'
import clsx from 'clsx'

const fmt = (n, decimals = 2) => {
  if (n == null) return '—'
  return n.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
}

const fmtDollar = (n) => {
  if (n == null) return '—'
  const abs = Math.abs(n)
  const prefix = n >= 0 ? '+$' : '-$'
  return prefix + abs.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

const fmtPct = (n) => {
  if (n == null) return '—'
  return (n >= 0 ? '+' : '') + fmt(n) + '%'
}

function StatCard({ label, dollar, pct, isTotal = false }) {
  const isGain = (dollar ?? pct ?? 0) >= 0
  return (
    <div className="bg-surface-card border border-surface-border rounded-xl p-4 flex flex-col gap-1">
      <span className="text-xs text-neutral uppercase tracking-widest">{label}</span>
      {isTotal ? (
        <span className="text-2xl font-bold text-white">${fmt(dollar)}</span>
      ) : (
        <>
          <span className={clsx('text-xl font-bold', isGain ? 'text-gain' : 'text-loss')}>
            {fmtDollar(dollar)}
          </span>
          <span className={clsx('text-sm font-medium', isGain ? 'text-gain' : 'text-loss')}>
            {fmtPct(pct)}
          </span>
        </>
      )}
    </div>
  )
}

export default function SummaryCards({ summary, loading }) {
  if (loading) {
    return (
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3 mb-6">
        {Array.from({ length: 7 }).map((_, i) => (
          <div key={i} className="bg-surface-card border border-surface-border rounded-xl p-4 h-24 animate-pulse" />
        ))}
      </div>
    )
  }

  if (!summary) return null

  const totalGain = summary.total_market_value - summary.total_cost_basis

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3 mb-6">
      {/* Total Value */}
      <div className="bg-surface-card border border-surface-border rounded-xl p-4 flex flex-col gap-1 col-span-2 md:col-span-1">
        <span className="text-xs text-neutral uppercase tracking-widest">Portfolio Value</span>
        <span className="text-2xl font-bold text-white">
          ${fmt(summary.total_market_value)}
        </span>
        <span className="text-xs text-neutral">{summary.holding_count} positions</span>
      </div>

      {/* All-time Return */}
      <div className="bg-surface-card border border-surface-border rounded-xl p-4 flex flex-col gap-1">
        <span className="text-xs text-neutral uppercase tracking-widest">Total Return</span>
        <span className={clsx('text-xl font-bold', totalGain >= 0 ? 'text-gain' : 'text-loss')}>
          {fmtDollar(totalGain)}
        </span>
        <span className={clsx('text-sm', totalGain >= 0 ? 'text-gain' : 'text-loss')}>
          {fmtPct(summary.total_return_pct)}
        </span>
      </div>

      <StatCard label="24h" dollar={summary.day_return_dollar} pct={summary.day_return_pct} />
      <StatCard label="7 Day" dollar={summary.week_return_dollar} pct={summary.week_return_pct} />
      <StatCard label="YTD" dollar={summary.ytd_return_dollar} pct={summary.ytd_return_pct} />
      <StatCard label="1 Year" dollar={summary.one_year_return_dollar} pct={summary.one_year_return_pct} />
      <StatCard label="5 Year" dollar={summary.five_year_return_dollar} pct={summary.five_year_return_pct} />
    </div>
  )
}
