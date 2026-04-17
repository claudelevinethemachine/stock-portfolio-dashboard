import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

// ── Holdings ──────────────────────────────────────────────────────────────────

export const getHoldings = (params = {}) =>
  api.get('/holdings', { params }).then(r => r.data)

export const addHolding = (data) =>
  api.post('/holdings', data).then(r => r.data)

export const updateHolding = (id, data) =>
  api.put(`/holdings/${id}`, data).then(r => r.data)

export const deleteHolding = (id) =>
  api.delete(`/holdings/${id}`).then(r => r.data)

export const clearHoldings = (broker) =>
  api.delete('/holdings', { params: broker ? { broker } : {} }).then(r => r.data)

// ── Portfolio ─────────────────────────────────────────────────────────────────

export const getPortfolioSummary = (broker, accountType) => {
  const params = {}
  if (broker) params.broker = broker
  if (accountType) params.account_type = accountType
  return api.get('/portfolio/summary', { params }).then(r => r.data)
}

// ── Charts ────────────────────────────────────────────────────────────────────

export const getStockChart = (ticker, period = '1y') =>
  api.get(`/charts/${ticker}`, { params: { period } }).then(r => r.data)

export const getPortfolioChart = (period = '1y', broker, accountType) => {
  const params = { period }
  if (broker) params.broker = broker
  if (accountType) params.account_type = accountType
  return api.get('/charts/portfolio/value', { params }).then(r => r.data)
}

// ── Allocation ────────────────────────────────────────────────────────────────

export const getAllocation = (broker, accountType) => {
  const params = {}
  if (broker) params.broker = broker
  if (accountType) params.account_type = accountType
  return api.get('/allocation', { params }).then(r => r.data)
}

// ── Upload ────────────────────────────────────────────────────────────────────

export const uploadSchwab = (file, accountType = 'Brokerage', replace = false) => {
  const form = new FormData()
  form.append('file', file)
  form.append('account_type', accountType)
  form.append('replace', replace)
  return api.post('/upload/schwab', form).then(r => r.data)
}

export const uploadFidelity = (file, replace = false) => {
  const form = new FormData()
  form.append('file', file)
  form.append('replace', replace)
  return api.post('/upload/fidelity', form).then(r => r.data)
}

export const uploadRobinhood = (file, replace = false) => {
  const form = new FormData()
  form.append('file', file)
  form.append('replace', replace)
  return api.post('/upload/robinhood', form).then(r => r.data)
}

export const loadMockData = () =>
  api.post('/load-mock-data').then(r => r.data)

export const resetAndReimport = () =>
  api.post('/reset-and-reimport').then(r => r.data)

export const getStatus = () =>
  api.get('/status').then(r => r.data)

// ── Asset Type Allocation ─────────────────────────────────────────────────────

export const getAssetAllocation = (broker, accountType) => {
  const params = {}
  if (broker) params.broker = broker
  if (accountType) params.account_type = accountType
  return api.get('/asset-allocation', { params }).then(r => r.data)
}

// ── Benchmark ─────────────────────────────────────────────────────────────────

export const getBenchmark = (period = '1y', broker, accountType) => {
  const params = { period }
  if (broker) params.broker = broker
  if (accountType) params.account_type = accountType
  return api.get('/benchmark', { params }).then(r => r.data)
}

// ── Dividends ─────────────────────────────────────────────────────────────────

export const getDividendSummary = (broker, accountType) => {
  const params = {}
  if (broker) params.broker = broker
  if (accountType) params.account_type = accountType
  return api.get('/dividends/summary', { params }).then(r => r.data)
}

// ── Sectors ───────────────────────────────────────────────────────────────────

export const getSectors = (broker) =>
  api.get('/sectors', { params: broker ? { broker } : {} }).then(r => r.data)
