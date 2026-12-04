import React from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import Dashboard from '../pages/Dashboard'

function renderDashboard(connect = true) {
  const view = render(<MemoryRouter><Dashboard /></MemoryRouter>)
  if (connect) {
    fireEvent.change(screen.getByLabelText('Operator token'), { target: { value: 'test-token' } })
    fireEvent.click(screen.getByRole('button', { name: 'Connect' }))
  }
  return view
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe('dashboard connection', () => {
  it('does not request data until a token is provided', () => {
    const fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
    renderDashboard(false)
    expect(screen.getByText('Enter an operator token to view live data.')).toBeTruthy()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('clears a rejected token without retrying', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 401 }))
    renderDashboard()
    expect(await screen.findByText('Access denied. Enter a valid operator token.')).toBeTruthy()
    expect((screen.getByLabelText('Operator token') as HTMLInputElement).value).toBe('')
    expect(screen.queryByText('No active calls at the moment')).toBeNull()
  })

  it('loads live calls and does not display fabricated metrics', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ active_calls: [{ channel_id: 'abc', caller_id: '555123', start_time: '2026-01-01T12:00:00Z', status: 'active', context: {} }] }),
    })
    vi.stubGlobal('fetch', fetchMock)
    renderDashboard()
    expect(screen.getByText('Connecting to backend…')).toBeTruthy()
    expect(await screen.findByText('555123')).toBeTruthy()
    expect(screen.getByText('Backend connected. Other metrics are not yet available.')).toBeTruthy()
    expect(screen.getByText('Active Calls (1)')).toBeTruthy()
    expect(screen.queryByText('24')).toBeNull()
    expect(fetchMock.mock.calls[0][0]).toBe('/api/calls/active')
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe('Bearer test-token')
  })

  it('shows unavailable instead of claiming zero calls on network errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')))
    renderDashboard()
    expect(await screen.findByText('Backend unavailable. Retrying automatically.')).toBeTruthy()
    expect(screen.getByText('Call data unavailable')).toBeTruthy()
    expect(screen.queryByText('No active calls at the moment')).toBeNull()
    expect(screen.queryByText('Online')).toBeNull()
  })

  it('treats a malformed response as unavailable', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ active_calls: null }) }))
    renderDashboard()
    expect(await screen.findByText('Call data unavailable')).toBeTruthy()
  })

  it('retries after a failure and displays recovered data', async () => {
    vi.useFakeTimers()
    const fetchMock = vi.fn().mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce({ ok: true, json: async () => ({ active_calls: [] }) })
    vi.stubGlobal('fetch', fetchMock)
    renderDashboard()
    await act(async () => { await Promise.resolve() })
    expect(screen.getByText('Call data unavailable')).toBeTruthy()
    await act(async () => { await vi.advanceTimersByTimeAsync(5000) })
    expect(screen.getByText('No active calls at the moment')).toBeTruthy()
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('aborts an outstanding request on unmount', async () => {
    let signal: AbortSignal | undefined
    vi.stubGlobal('fetch', vi.fn((_url, options) => {
      signal = options.signal
      return new Promise(() => {})
    }))
    const view = renderDashboard()
    await waitFor(() => expect(signal).toBeDefined())
    view.unmount()
    expect(signal?.aborted).toBe(true)
  })
})
