import React, { useState, useEffect } from 'react'
import { X } from 'lucide-react'
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer
} from 'recharts'
import { getStockChart } from '../api'
import clsx from 'clsx'

const PERIODS = ['1d', '7d', 'ytd', '1y', '5y']

const formatDate = (str, period) => {
  const d = new Date(str)
  if (period === '1d') return d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
  if (period === '7d') return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
  if (period === 'ytd' || period === '1y') return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
  return d.toLocaleDateString('en-US', { month: 'short', year: '2-digit' })
}

const CustomTooltip = ({ active, payload, label, period }) => {
  if (!active || !payload?.length) return null
  return (
    <div className="bg-surface-card border border-surface-border rounded-lg px-3 py-2 shadow-xl">
      <div className="text-xs text-neutral mb-1">{formatDate(label, period)}</div>
      <div className="text-white font-bold">${payload[0].value?.toFixed(2)}</div>
    </div>
  )
}

export default function StockModal({ ticker, holding, onClose }) {
  const [period, setPeriod] = useState('1y')
  const [chartData, setChartData] = useState([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!ticker) return
    setLoading(true)
    getStockChart(ticker, period)
      .then(res => setChartData(res.data || []))
      .catch(() => setChartData([]))
      .finally(() => setLoading(false))
  }, [ticker, period])

  if (!ticker) return null

  const firstVal = chartData[0]?.value
  const lastVal = chartData[chartData.length - 1]?.value
  const change = firstVal && lastVal ? lastVal - firstVal : null
  const changePct = firstVal && change ? (change / firstVal) * 100 : null
  const isGain = (change ?? 0) >= 0

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="bg-surface-card border border-surface-border rounded-2xl w-full max-w-2xl shadow-2xl"
        onClick={e => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between p-5 border-b border-surface-border">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-xl font-bold text-white">{ticker}</h2>
              {holding?.name && <span className="text-neutral text-sm">{holding.name}</span>}
            </div>
            {holding && (
              <div className="flex gap-4 mt-1 text-sm">
                <span className="text-neutral">{holding.shares?.toFixed(4)} shares</span>
                <span className="text-neutral">{holding.broker} · {holding.account_type}</span>
                {holding.current_price && (
                  <span className="text-white font-medium">${holding.current_price?.toFixed(2)}</span>
                )}
              </div>
            )}
          </div>
          <button onClick={onClose} className="text-neutral hover:text-white transition-colors mt-1">
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Returns row */}
        {holding && (
          <div className="grid grid-cols-4 gap-3 p-5 border-b border-surface-border">
            {[
              { label: '24h', val: holding.day_return_pct },
              { label: 'YTD', val: holding.ytd_return_pct },
              { label: '1Y', val: holding.one_year_return_pct },
              { label: '5Y', val: holding.five_year_return_pct },
            ].map(item => (
              <div key={item.label} className="text-center">
                <div className="text-xs text-neutral uppercase tracking-wide">{item.label}</div>
                <div className={clsx('text-sm font-bold', (item.val ?? 0) >= 0 ? 'text-gain' : 'text-loss')}>
                  {item.val != null ? ((item.val >= 0 ? '+' : '') + item.val.toFixed(2) + '%') : '—'}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Chart */}
        <div className="p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              {change != null && (
                <span className={clsx('text-sm font-medium', isGain ? 'text-gain' : 'text-loss')}>
                  {isGain ? '+' : ''}${Math.abs(change).toFixed(2)} ({isGain ? '+' : ''}{changePct?.toFixed(2)}%) this period
                </span>
              )}
            </div>
            <div className="flex gap-1">
              {PERIODS.map(p => (
                <button
                  key={p}
                  onClick={() => setPeriod(p)}
                  className={clsx(
                    'px-2.5 py-1 text-xs rounded-lg font-medium transition-colors',
                    period === p ? 'bg-brand text-white' : 'text-neutral hover:text-white hover:bg-surface-hover'
                  )}
                >
                  {p.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className="h-48 flex items-center justify-center text-neutral text-sm">Loading…</div>
          ) : (
            <ResponsiveContainer width="100%" height={200}>
              <AreaChart data={chartData} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="stockGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor={isGain ? '#22c55e' : '#ef4444'} stopOpacity={0.25} />
                    <stop offset="95%" stopColor={isGain ? '#22c55e' : '#ef4444'} stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" vertical={false} />
                <XAxis
                  dataKey="date"
                  tickFormatter={str => formatDate(str, period)}
                  tick={{ fill: '#64748b', fontSize: 10 }}
                  axisLine={false}
                  tickLine={false}
                  interval="preserveStartEnd"
                />
                <YAxis
                  tickFormatter={v => '$' + v.toFixed(0)}
                  tick={{ fill: '#64748b', fontSize: 10 }}
                  axisLine={false}
                  tickLine={false}
                  width={50}
                />
                <Tooltip content={<CustomTooltip period={period} />} />
                <Area
                  type="monotone"
                  dataKey="value"
                  stroke={isGain ? '#22c55e' : '#ef4444'}
                  strokeWidth={2}
                  fill="url(#stockGrad)"
                  dot={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </div>
  )
}
