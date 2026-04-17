import React, { useEffect, useState } from 'react'
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import { getAssetAllocation } from '../api'

// Fixed colors per asset type for consistency
const ASSET_COLORS = {
  'Stock':       '#3b82f6',
  'ETF':         '#22c55e',
  'Mutual Fund': '#f59e0b',
  'Bond':        '#a855f7',
  'Other':       '#64748b',
}

const fmt$ = (n) =>
  n == null ? '—' : '$' + n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

const CustomTooltip = ({ active, payload }) => {
  if (!active || !payload?.length) return null
  const item = payload[0].payload
  return (
    <div className="bg-surface-card border border-surface-border rounded-lg px-3 py-2 shadow-xl">
      <div className="font-bold text-white">{item.asset_type}</div>
      <div className="text-xs text-neutral mt-0.5">{item.count} position{item.count !== 1 ? 's' : ''}</div>
      <div className="text-sm text-white mt-1">{fmt$(item.market_value)}</div>
      <div className="text-xs text-neutral">{item.weight_pct?.toFixed(2)}% of portfolio</div>
    </div>
  )
}

export default function AllocationChart({ broker, accountType, refresh }) {
  const [data, setData]     = useState([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setLoading(true)
    getAssetAllocation(broker, accountType)
      .then(setData)
      .catch(() => setData([]))
      .finally(() => setLoading(false))
  }, [broker, accountType, refresh])

  if (loading) return (
    <div className="bg-surface-card border border-surface-border rounded-xl p-5 h-72 flex items-center justify-center text-neutral text-sm animate-pulse">
      Loading…
    </div>
  )
  if (!data.length) return (
    <div className="bg-surface-card border border-surface-border rounded-xl p-5 h-72 flex items-center justify-center text-neutral text-sm">
      No data
    </div>
  )

  return (
    <div className="bg-surface-card border border-surface-border rounded-xl p-5">
      <h2 className="text-base font-semibold text-white mb-4">Asset Mix</h2>

      <ResponsiveContainer width="100%" height={220}>
        <PieChart>
          <Pie
            data={data}
            dataKey="weight_pct"
            nameKey="asset_type"
            cx="50%"
            cy="50%"
            outerRadius={85}
            innerRadius={48}
            paddingAngle={data.length > 1 ? 2 : 0}
          >
            {data.map((entry, i) => (
              <Cell
                key={i}
                fill={ASSET_COLORS[entry.asset_type] ?? '#64748b'}
              />
            ))}
          </Pie>
          <Tooltip content={<CustomTooltip />} />
          <Legend
            formatter={(value) => <span className="text-xs text-neutral">{value}</span>}
            iconType="circle"
            iconSize={8}
          />
        </PieChart>
      </ResponsiveContainer>

      {/* Summary rows */}
      <div className="mt-3 border-t border-surface-border pt-3 space-y-2">
        {data.map((item) => (
          <div key={item.asset_type} className="flex items-center justify-between text-xs">
            <div className="flex items-center gap-2">
              <span
                className="w-2 h-2 rounded-full flex-shrink-0"
                style={{ backgroundColor: ASSET_COLORS[item.asset_type] ?? '#64748b' }}
              />
              <span className="text-neutral">{item.asset_type}</span>
              <span className="text-neutral/50">({item.count})</span>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-white">{fmt$(item.market_value)}</span>
              <span className="text-neutral w-10 text-right">{item.weight_pct.toFixed(1)}%</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
