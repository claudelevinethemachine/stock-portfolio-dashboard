import React, { useState, useEffect } from 'react'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend, ReferenceLine
} from 'recharts'
import { getBenchmark } from '../api'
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
    <div className="bg-surface-card border border-surface-border rounded-lg px-3 py-2 shadow-xl text-sm">
      <div className="text-xs text-neutral mb-2">{formatDate(label, period)}</div>
      {payload.map(p => (
        <div key={p.dataKey} className="flex justify-between gap-4">
          <span style={{ color: p.color }}>{p.name}</span>
          <span className={clsx('font-bold', (p.value ?? 0) >= 0 ? 'text-gain' : 'text-loss')}>
            {(p.value >= 0 ? '+' : '')}{p.value?.toFixed(2)}%
          </span>
        </div>
      ))}
    </div>
  )
}

// Merge portfolio + SPY series by date (they may not align perfectly)
function mergeSeriesData(portfolioData, spyData) {
  const byDate = {}
  portfolioData.forEach(p => {
    byDate[p.date] = { date: p.date, portfolio: p.value }
  })
  spyData.forEach(p => {
    if (byDate[p.date]) {
      byDate[p.date].spy = p.value
    } else {
      byDate[p.date] = { date: p.date, spy: p.value }
    }
  })
  return Object.values(byDate).sort((a, b) => a.date.localeCompare(b.date))
}

export default function BenchmarkChart({ broker, accountType, refresh, pricesReady }) {
  const [period, setPeriod] = useState('1y')
  const [data, setData] = useState([])
  const [loading, setLoading] = useState(false)
  const [portfolioFinal, setPortfolioFinal] = useState(null)
  const [spyFinal, setSpyFinal] = useState(null)

  // Only fetch once prices are ready — same rationale as PortfolioChart.
  // After pre-warm, portfolio 1y series is served from cache.
  // SPY (single ticker) is fetched live but that's just 1 request, not 91.
  useEffect(() => {
    if (!pricesReady) return
    setLoading(true)
    getBenchmark(period, broker, accountType)
      .then(res => {
        const merged = mergeSeriesData(res.portfolio || [], res.spy || [])
        setData(merged)
        const portLast = (res.portfolio || []).slice(-1)[0]?.value
        const spyLast = (res.spy || []).slice(-1)[0]?.value
        setPortfolioFinal(portLast ?? null)
        setSpyFinal(spyLast ?? null)
      })
      .catch(() => setData([]))
      .finally(() => setLoading(false))
  }, [period, broker, accountType, refresh, pricesReady])

  const delta = portfolioFinal != null && spyFinal != null ? portfolioFinal - spyFinal : null

  return (
    <div className="bg-surface-card border border-surface-border rounded-xl p-5 mb-6">
      <div className="flex items-start justify-between mb-4">
        <div>
          <h2 className="text-base font-semibold text-white">Portfolio vs S&P 500</h2>
          <div className="flex gap-4 mt-1 text-sm">
            {portfolioFinal != null && (
              <span className={clsx('font-medium', portfolioFinal >= 0 ? 'text-gain' : 'text-loss')}>
                You: {portfolioFinal >= 0 ? '+' : ''}{portfolioFinal.toFixed(2)}%
              </span>
            )}
            {spyFinal != null && (
              <span className={clsx('font-medium', spyFinal >= 0 ? 'text-gain' : 'text-loss')}>
                S&P 500: {spyFinal >= 0 ? '+' : ''}{spyFinal.toFixed(2)}%
              </span>
            )}
            {delta != null && (
              <span className={clsx('font-medium', delta >= 0 ? 'text-gain' : 'text-loss')}>
                {delta >= 0 ? '▲' : '▼'} {Math.abs(delta).toFixed(2)}% vs index
              </span>
            )}
          </div>
        </div>
        <div className="flex gap-1">
          {PERIODS.map(p => (
            <button
              key={p}
              onClick={() => setPeriod(p)}
              className={clsx(
                'px-3 py-1 text-xs rounded-lg font-medium transition-colors',
                period === p ? 'bg-brand text-white' : 'text-neutral hover:text-white hover:bg-surface-hover'
              )}
            >
              {p.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      {!pricesReady ? (
        <div className="h-52 flex items-center justify-center text-neutral text-sm animate-pulse">
          Waiting for prices…
        </div>
      ) : loading ? (
        <div className="h-52 flex items-center justify-center text-neutral text-sm">Loading…</div>
      ) : data.length === 0 ? (
        <div className="h-52 flex items-center justify-center text-neutral text-sm">Add holdings to see benchmark comparison</div>
      ) : (
        <ResponsiveContainer width="100%" height={220}>
          <LineChart data={data} margin={{ top: 4, right: 4, left: 0, bottom: 0 }}>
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
              tickFormatter={v => (v >= 0 ? '+' : '') + v.toFixed(1) + '%'}
              tick={{ fill: '#64748b', fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              width={58}
            />
            <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 4" />
            <Tooltip content={<CustomTooltip period={period} />} />
            <Legend
              formatter={(value) => (
                <span className="text-xs text-neutral">
                  {value === 'portfolio' ? 'My Portfolio' : 'S&P 500 (SPY)'}
                </span>
              )}
              iconType="circle"
              iconSize={8}
            />
            <Line
              type="monotone"
              dataKey="portfolio"
              name="portfolio"
              stroke="#3b82f6"
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 4 }}
              connectNulls
            />
            <Line
              type="monotone"
              dataKey="spy"
              name="spy"
              stroke="#94a3b8"
              strokeWidth={1.5}
              strokeDasharray="5 3"
              dot={false}
              activeDot={{ r: 4 }}
              connectNulls
            />
          </LineChart>
        </ResponsiveContainer>
      )}
    </div>
  )
}
