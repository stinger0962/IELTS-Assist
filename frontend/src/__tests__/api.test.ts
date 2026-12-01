import { describe, it, expect, beforeEach, vi, afterEach } from 'vitest'
import axios, { AxiosError } from 'axios'
import type { InternalAxiosRequestConfig } from 'axios'
import { api, authAPI } from '../api'
import { useAppStore } from '../store'

describe('API Configuration', () => {
  it('should have a base URL configured', () => {
    expect(api.defaults.baseURL).toBeDefined()
  })

  it('should have Content-Type header set to application/json', () => {
    expect(api.defaults.headers['Content-Type']).toBe('application/json')
  })

  it('should have request interceptor for auth token', () => {
    // Axios interceptors are stored in an array (may be null when cleared)
    expect((api.interceptors.request.handlers?.length ?? 0)).toBeGreaterThan(0)
  })

  it('should have response interceptor for error handling', () => {
    expect((api.interceptors.response.handlers?.length ?? 0)).toBeGreaterThan(0)
  })
})

// These tests guard against the login Content-Type regression that caused
// hours of debugging. The backend login endpoint (OAuth2PasswordRequestForm)
// REQUIRES application/x-www-form-urlencoded. If Axios sends application/json
// instead, FastAPI returns 422 Unprocessable Content.
describe('authAPI.login request format', () => {
  let postSpy: ReturnType<typeof vi.spyOn>

  beforeEach(() => {
    // Spy on bare axios.post (not the api instance) — that's what login uses
    postSpy = vi.spyOn(axios, 'post').mockResolvedValue({ data: { access_token: 'tok', token_type: 'bearer' } })
  })

  afterEach(() => {
    postSpy.mockRestore()
  })

  it('sends Content-Type: application/x-www-form-urlencoded', async () => {
    await authAPI.login('user@example.com', 'pass123')
    const config = postSpy.mock.calls[0][2] as Record<string, unknown>
    const headers = config?.headers as Record<string, string>
    expect(headers?.['Content-Type']).toBe('application/x-www-form-urlencoded')
  })

  it('sends body as a plain URL-encoded string (not JSON or URLSearchParams object)', async () => {
    await authAPI.login('user@example.com', 'pass123')
    const body = postSpy.mock.calls[0][1]
    // Must be a string — when data is a string, Axios skips type detection
    // and cannot override our explicit Content-Type header
    expect(typeof body).toBe('string')
  })

  it('uses "username" field name for the email value (required by OAuth2PasswordRequestForm)', async () => {
    await authAPI.login('user@example.com', 'pass123')
    const body = postSpy.mock.calls[0][1] as string
    const params = new URLSearchParams(body)
    // OAuth2PasswordRequestForm reads "username", not "email"
    expect(params.get('username')).toBe('user@example.com')
    expect(params.get('password')).toBe('pass123')
    // Must NOT use "email" as the field name
    expect(params.get('email')).toBeNull()
  })

  it('encodes special characters in email and password', async () => {
    await authAPI.login('test+tag@ex.com', 'p@ss w0rd!')
    const body = postSpy.mock.calls[0][1] as string
    const params = new URLSearchParams(body)
    expect(params.get('username')).toBe('test+tag@ex.com')
    expect(params.get('password')).toBe('p@ss w0rd!')
  })
})

describe('Session-bound authentication requests', () => {
  const originalAdapter = api.defaults.adapter
  const ok = (config: InternalAxiosRequestConfig) =>
    ({ config, data: {}, headers: {}, status: 200, statusText: 'OK' })

  beforeEach(() => {
    useAppStore.getState().logout()
  })

  afterEach(() => {
    api.defaults.adapter = originalAdapter
    useAppStore.getState().logout()
  })

  it('preserves an explicit login token and signal rather than overwriting them from the store', async () => {
    const request = vi.fn(async (config: InternalAxiosRequestConfig) => ok(config))
    api.defaults.adapter = request
    useAppStore.getState().setToken('previous-token')
    const signal = new AbortController().signal
    await authAPI.me('login-token', signal)
    const [config] = request.mock.calls[0]
    expect(config.headers.get('Authorization')).toBe('Bearer login-token')
    expect(config.signal).toBe(signal)
  })

  it.each([
    ['401 for stored token, profile still unknown', 'current', undefined, 401, null],
    ['401 for another token', 'current', 'stale', 401, 'current'],
    ['unauthenticated 401', null, undefined, 401, null],
    ['503 for stored token', 'current', undefined, 503, 'current'],
    ['network failure for stored token', 'current', undefined, undefined, 'current'],
  ] as const)('%s', async (_, stored, explicit, status, retained) => {
    if (stored) useAppStore.getState().setToken(stored)
    api.defaults.adapter = async config => {
      expect(config.headers.get('Authorization')).toBe(
        explicit || stored ? `Bearer ${explicit ?? stored}` : undefined,
      )
      throw new AxiosError('fixture', 'FIXTURE', config, undefined,
        status ? { ...ok(config), status } : undefined)
    }
    await expect(authAPI.me(explicit)).rejects.toThrow('fixture')
    expect(useAppStore.getState().token).toBe(retained)
  })
})
