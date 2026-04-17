import React, { useState, useEffect } from 'react'
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer
} from 'recharts'
import { getPortfolioChart } from '../api'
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
      <div className="text-white font-bold">${payload[0].value?.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</div>
    </div>
  )
}

export default function PortfolioChart({ broker, accountType, refresh, pricesReady }) {
  const [period, setPeriod] = useState('1y')
  const [data, setData] = useState([])
  const [loading, setLoading] = useState(false)

  // Only fetch chart data once prices are ready (pre-warm complete).
  // Before that, the backend would call yfinance for every ticker — flooding
  // the rate limit. Once pricesReady=true, 1y data is served from cache.
  useEffect(() => {
    if (!pricesReady) return
    setLoading(true)
    getPortfolioChart(period, broker, accountType)
      .then(res => setData(res.data || []))
      .catch(() => setData([]))
      .finally(() => setLoading(false))
  }, [period, broker, accountType, refresh, pricesReady])

  const firstVal = data[0]?.value
  const lastVal = data[data.length - 1]?.value
  const change = firstVal && lastVal ? lastVal - firstVal : null
  const changePct = firstVal && change ? (change / firstVal) * 100 : null
  const isGain = (change ?? 0) >= 0

  return (
    <div className="bg-surface-card border border-surface-border rounded-xl p-5 mb-6">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-base font-semibold text-white">Portfolio Value</h2>
          {change != null && (
            <span className={clsx('text-sm font-medium', isGain ? 'text-gain' : 'text-loss')}>
              {isGain ? '+' : ''}{change.toLocaleString('en-US', { style: 'currency', currency: 'USD' })}
              {' '}({isGain ? '+' : ''}{changePct?.toFixed(2)}%)
            </span>
          )}
        </div>
        <div className="flex gap-1">
          {PERIODS.map(p => (
            <button
              key={p}
              onClick={() => setPeriod(p)}
              className={clsx(
                'px-3 py-1 text-xs rounded-lg font-medium transition-colors',
                period === p
                  ? 'bg-brand text-white'
                  : 'text-neutral hover:text-white hover:bg-surface-hover'
              )}
            >
              {p.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      {!pricesReady ? (
        <div className="h-48 flex items-center justify-center text-neutral text-sm animate-pulse">
          Waiting for prices…
        </div>
      ) : loading ? (
        <div className="h-48 flex items-center justify-center text-neutral text-sm">Loading…</div>
      ) : data.length === 0 ? (
        <div className="h-48 flex items-center justify-center text-neutral text-sm">No data — add holdings first</div>
      ) : (
        <ResponsiveContainer width="100%" height={220}>
          <AreaChart data={data} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id="portfolioGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor={isGain ? '#22c55e' : '#ef4444'} stopOpacity={0.25} />
                <stop offset="95%" stopColor={isGain ? '#22c55e' : '#ef4444'} stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="#334155" vertical={false} />
            <XAxis
              dataKey="date"
              tickFormatter={str => formatDate(str, period)}
              tick={{ fill: '#64748b', fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              interval="preserveStartEnd"
            />
            <YAxis
              tickFormatter={v => '$' + (v >= 1000 ? (v / 1000).toFixed(0) + 'k' : v.toFixed(0))}
              tick={{ fill: '#64748b', fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              width={56}
            />
            <Tooltip content={<CustomTooltip period={period} />} />
            <Area
              type="monotone"
              dataKey="value"
              stroke={isGain ? '#22c55e' : '#ef4444'}
              strokeWidth={2}
              fill="url(#portfolioGrad)"
              dot={false}
              activeDot={{ r: 4, fill: isGain ? '#22c55e' : '#ef4444' }}
            />
          </AreaChart>
        </ResponsiveContainer>
      )}
    </div>
  )
}
