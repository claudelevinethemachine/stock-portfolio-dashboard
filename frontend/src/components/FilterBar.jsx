import React from 'react'
import { Search, Filter } from 'lucide-react'

export default function FilterBar({ filters, setFilters, brokers, accountTypes }) {
  return (
    <div className="flex flex-wrap gap-3 mb-4">
      {/* Search */}
      <div className="relative flex-1 min-w-[160px]">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-neutral w-4 h-4" />
        <input
          type="text"
          placeholder="Search ticker…"
          value={filters.ticker}
          onChange={e => setFilters(f => ({ ...f, ticker: e.target.value }))}
          className="w-full bg-surface-card border border-surface-border rounded-lg pl-9 pr-3 py-2 text-sm text-white placeholder-neutral focus:outline-none focus:border-brand"
        />
      </div>

      {/* Broker filter */}
      <select
        value={filters.broker}
        onChange={e => setFilters(f => ({ ...f, broker: e.target.value }))}
        className="bg-surface-card border border-surface-border rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-brand"
      >
        <option value="">All Brokers</option>
        {brokers.map(b => <option key={b} value={b}>{b}</option>)}
      </select>

      {/* Account type filter */}
      <select
        value={filters.accountType}
        onChange={e => setFilters(f => ({ ...f, accountType: e.target.value }))}
        className="bg-surface-card border border-surface-border rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-brand"
      >
        <option value="">All Accounts</option>
        {accountTypes.map(t => <option key={t} value={t}>{t}</option>)}
      </select>
    </div>
  )
}
