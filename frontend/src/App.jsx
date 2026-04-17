import React, { useState, useEffect, useCallback, useRef } from 'react'
import { RefreshCw, TrendingUp, Clock } from 'lucide-react'
import toast from 'react-hot-toast'
import clsx from 'clsx'

import SummaryCards from './components/SummaryCards'
import FilterBar from './components/FilterBar'
import HoldingsTable from './components/HoldingsTable'
import PortfolioChart from './components/PortfolioChart'
import BenchmarkChart from './components/BenchmarkChart'
import AllocationChart from './components/AllocationChart'
import DividendPanel from './components/DividendPanel'
import StockModal from './components/StockModal'
import EditModal from './components/EditModal'
import UploadPanel from './components/UploadPanel'

import { getHoldings, getPortfolioSummary, updateHolding, deleteHolding, getStatus } from './api'

export default function App() {
  const [holdings, setHoldings] = useState([])
  const [summary, setSummary] = useState(null)
  const [loadingHoldings, setLoadingHoldings] = useState(false)
  const [loadingSummary, setLoadingSummary] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)
  const [priceStatus, setPriceStatus] = useState(null)  // { phase, cached, total }

  const [filters, setFilters] = useState({ broker: '', accountType: '', ticker: '' })
  const [selectedTicker, setSelectedTicker] = useState(null)
  const [editHolding, setEditHolding] = useState(null)

  const pollRef = useRef(null)

  const refresh = useCallback(() => setRefreshKey(k => k + 1), [])

  // ── Price status polling ──────────────────────────────────────────────────
  // Poll /api/status every 8 seconds until prices are ready.
  // Once "complete", stop polling and do a final data refresh.
  useEffect(() => {
    let stopped = false

    const poll = async () => {
      try {
        const status = await getStatus()
        if (stopped) return
        setPriceStatus(status)

        if (status.prices_ready) {
          // Pre-warm complete — refresh data one final time to load prices
          setRefreshKey(k => k + 1)
          return  // stop polling
        }

        // Still loading — poll again
        pollRef.current = setTimeout(poll, 8000)
      } catch {
        if (!stopped) pollRef.current = setTimeout(poll, 8000)
      }
    }

    poll()

    return () => {
      stopped = true
      if (pollRef.current) clearTimeout(pollRef.current)
    }
  }, [])

  // ── Holdings fetch ────────────────────────────────────────────────────────
  useEffect(() => {
    setLoadingHoldings(true)
    const params = {}
    if (filters.broker) params.broker = filters.broker
    if (filters.accountType) params.account_type = filters.accountType
    if (filters.ticker) params.ticker = filters.ticker

    getHoldings(params)
      .then(setHoldings)
      .catch(err => {
        if (err.code !== 'ERR_NETWORK') toast.error('Failed to load holdings')
      })
      .finally(() => setLoadingHoldings(false))
  }, [refreshKey, filters])

  // ── Summary fetch ─────────────────────────────────────────────────────────
  useEffect(() => {
    setLoadingSummary(true)
    getPortfolioSummary(filters.broker || null, filters.accountType || null)
      .then(setSummary)
      .catch(() => {})
      .finally(() => setLoadingSummary(false))
  }, [refreshKey, filters.broker, filters.accountType])

  const handleDelete = async (id) => {
    try {
      await deleteHolding(id)
      toast.success('Holding removed')
      refresh()
    } catch {
      toast.error('Failed to delete')
    }
  }

  const handleEdit = async (id, update) => {
    try {
      await updateHolding(id, update)
      toast.success('Updated')
      setEditHolding(null)
      refresh()
    } catch {
      toast.error('Failed to update')
    }
  }

  const selectedHolding = selectedTicker
    ? holdings.find(h => h.ticker === selectedTicker)
    : null

  const activeBrokers = [...new Set(holdings.map(h => h.broker))].sort()
  const activeAccountTypes = [...new Set(holdings.map(h => h.account_type))].sort()

  // Loading banner: show while pre-warm is running
  const pricesLoading = priceStatus && priceStatus.phase !== 'complete' && priceStatus.phase !== 'idle'
  const pricesReady = priceStatus?.prices_ready === true
  const priceProgress = priceStatus?.total > 0
    ? Math.round((priceStatus.cached / priceStatus.total) * 100)
    : 0

  return (
    <div className="min-h-screen bg-surface text-white">
      {/* Header */}
      <header className="sticky top-0 z-30 bg-surface/90 backdrop-blur border-b border-surface-border">
        <div className="max-w-[1600px] mx-auto px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-brand" />
            <span className="font-bold text-white text-lg">Portfolio</span>
            {summary?.brokers?.length > 0 && (
              <div className="flex gap-1.5 ml-3">
                {summary.brokers.map(b => (
                  <span key={b} className="text-xs bg-surface-card border border-surface-border px-2 py-0.5 rounded-full text-neutral">
                    {b}
                  </span>
                ))}
              </div>
            )}
          </div>
          <button
            onClick={refresh}
            disabled={loadingHoldings}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-neutral hover:text-white border border-surface-border hover:border-neutral rounded-lg transition-colors disabled:opacity-50"
          >
            <RefreshCw className={clsx('w-3.5 h-3.5', loadingHoldings && 'animate-spin')} />
            Refresh
          </button>
        </div>

        {/* Price loading progress bar */}
        {pricesLoading && (
          <div className="bg-brand/10 border-t border-brand/20 px-4 py-2 flex items-center gap-3">
            <Clock className="w-3.5 h-3.5 text-brand animate-pulse flex-shrink-0" />
            <div className="flex-1">
              <div className="flex items-center justify-between mb-1">
                <span className="text-xs text-brand-light">
                  Loading prices — {priceStatus.cached}/{priceStatus.total} tickers fetched
                </span>
                <span className="text-xs text-neutral">{priceProgress}%</span>
              </div>
              <div className="h-1 bg-surface-border rounded-full overflow-hidden">
                <div
                  className="h-full bg-brand rounded-full transition-all duration-500"
                  style={{ width: `${priceProgress}%` }}
                />
              </div>
            </div>
            <span className="text-xs text-neutral flex-shrink-0">Will refresh when ready</span>
          </div>
        )}
      </header>

      {/* Main */}
      <main className="max-w-[1600px] mx-auto px-4 py-6">
        <SummaryCards summary={summary} loading={loadingSummary} />
        <UploadPanel onRefresh={refresh} />
        <FilterBar
          filters={filters}
          setFilters={setFilters}
          brokers={activeBrokers}
          accountTypes={activeAccountTypes}
        />
        <HoldingsTable
          holdings={holdings}
          loading={loadingHoldings}
          onEdit={setEditHolding}
          onDelete={handleDelete}
          onSelectTicker={setSelectedTicker}
        />
        <DividendPanel broker={filters.broker || null} accountType={filters.accountType || null} refresh={refreshKey} />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
          <div className="lg:col-span-2">
            <PortfolioChart broker={filters.broker || null} accountType={filters.accountType || null} refresh={refreshKey} pricesReady={pricesReady} />
          </div>
          <div>
            <AllocationChart broker={filters.broker || null} accountType={filters.accountType || null} refresh={refreshKey} />
          </div>
        </div>
        <BenchmarkChart broker={filters.broker || null} accountType={filters.accountType || null} refresh={refreshKey} pricesReady={pricesReady} />
      </main>

      {selectedTicker && (
        <StockModal
          ticker={selectedTicker}
          holding={selectedHolding}
          onClose={() => setSelectedTicker(null)}
        />
      )}
      {editHolding && (
        <EditModal
          holding={editHolding}
          onSave={handleEdit}
          onClose={() => setEditHolding(null)}
        />
      )}
    </div>
  )
}
