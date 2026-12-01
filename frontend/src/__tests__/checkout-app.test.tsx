import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import axios, { AxiosError } from 'axios';
import type { AxiosResponse, InternalAxiosRequestConfig } from 'axios';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import { api } from '../api';
import { useAppStore } from '../store';

vi.mock('../deployment', () => ({
  APP_BASE: '/__ielts-billing-test/',
  IS_BILLING_TEST: true,
  appPath: (route: string) => '/__ielts-billing-test' + route,
  browserStorageKey: (key: string) => 'ielts-billing-test:' + key,
  sameOriginApiBase: () => '/__ielts-billing-test/api',
  practiceAudioUrl: () => '',
}));

const id = '1cc2ab9b-dd41-4c33-aaa1-f1ba2e9c8bb1';
const returnPath = '/__ielts-billing-test/checkout/return?order_id=' + id;
const learner = { id: 11, email: 'test@example.test', username: 'test', role: 'free' as const,
  target_band: 7, preferred_language: 'en', created_at: '2026-01-01' };
const status = { enabled: true, status: 'active', expires_at: null, writing_reviews_remaining: 10, full_mock_access: true };
const ok = (config: InternalAxiosRequestConfig, data: unknown): AxiosResponse =>
  ({ data, config, status: 200, statusText: 'OK', headers: {} });
const fail = (config: InternalAxiosRequestConfig, status?: number) =>
  new AxiosError('fixture failure', 'FIXTURE', config, undefined,
    status === undefined ? undefined : { ...ok(config, {}), status });
const storage = 'ielts-billing-test:ielts-assist-storage';
const originalAdapter = api.defaults.adapter;

function adapter(me: (c: InternalAxiosRequestConfig) => Promise<AxiosResponse>,
                 state: () => 'pending' | 'fulfilled' = () => 'fulfilled',
                 readOrder?: (c: InternalAxiosRequestConfig) => Promise<AxiosResponse>) {
  const request = vi.fn(async (config: InternalAxiosRequestConfig) => {
    expect(config.baseURL).toBe('/__ielts-billing-test/api');
    if (config.url === '/auth/me') return me(config);
    if (config.url === '/checkout/orders/' + id) {
      if (config.headers.get('Authorization') === 'Bearer new-token') throw fail(config, 404);
      if (readOrder) return readOrder(config);
      return ok(config, { id, state: state(), checkout_url: null, test_mode: true });
    }
    if (config.url === '/study-pass') return ok(config, status);
    throw new Error('Unexpected test request: ' + config.url);
  });
  api.defaults.adapter = request;
  return request;
}

function expectNoPurchase(request: ReturnType<typeof adapter>) {
  expect(request.mock.calls.filter(([config]) => config.method !== 'get')).toHaveLength(0);
}

beforeEach(async () => {
  useAppStore.getState().logout();
  localStorage.setItem(storage, JSON.stringify({ state: { token: 'original', language: 'en', theme: 'light' }, version: 0 }));
  await useAppStore.persist.rehydrate();
  window.history.replaceState({}, '', returnPath);
});

afterEach(() => {
  cleanup();
  useAppStore.getState().logout();
  localStorage.clear();
  api.defaults.adapter = originalAdapter;
  vi.restoreAllMocks();
});

describe('Stripe test return through the app shell', () => {
  it.each([503, undefined])('keeps the receipt through a transient /auth/me failure (%s)', async responseStatus => {
    let settled = false;
    const me = vi.fn(async (config: InternalAxiosRequestConfig) => {
      if (!settled) throw fail(config, responseStatus);
      return ok(config, learner);
    });
    const request = adapter(me,
      () => settled ? 'fulfilled' : 'pending');
    render(<App />);
    await screen.findByText('Payment confirmation is pending. Access is not active yet.');
    expect(useAppStore.getState().token).toBe('original');
    expect(screen.queryByRole('link', { name: 'Sign in to check your test order' })).not.toBeInTheDocument();
    settled = true;
    fireEvent.click(screen.getByRole('button', { name: 'Check again' }));
    expect(await screen.findByText('Test order fulfilled.')).toBeInTheDocument();
    expect(await screen.findByText(/^Pass active/)).toBeInTheDocument();
    expect(useAppStore.getState().user).toBeNull();
    fireEvent.focus(window);
    await waitFor(() => expect(useAppStore.getState().user?.id).toBe(learner.id));
    fireEvent.focus(window);
    expect(me).toHaveBeenCalledTimes(2);
    expectNoPurchase(request);
  });

  it('clears a genuinely invalid session and returns to the exact receipt after sign-in', async () => {
    const request = adapter(async config => {
      if (config.headers.get('Authorization') === 'Bearer original') throw fail(config, 401);
      expect(config.headers.get('Authorization')).toBe('Bearer renewed');
      return ok(config, learner);
    });
    vi.spyOn(axios, 'post').mockResolvedValue({ data: { access_token: 'renewed' } });
    render(<App />);
    const link = await screen.findByRole('link', { name: 'Sign in to check your test order' });
    expect(useAppStore.getState().token).toBeNull();
    expect(new URL(link.getAttribute('href')!, window.location.origin).searchParams.get('returnTo'))
      .toBe('/checkout/return?order_id=' + id);
    fireEvent.click(link);
    fireEvent.change(screen.getByPlaceholderText('your@email.com'), { target: { value: learner.email } });
    fireEvent.change(screen.getByPlaceholderText('••••••••'), { target: { value: 'test-password' } });
    fireEvent.submit(screen.getByPlaceholderText('your@email.com').closest('form')!);
    expect(await screen.findByText('Test order fulfilled.')).toBeInTheDocument();
    expect(await screen.findByText(/^Pass active/)).toBeInTheDocument();
    expect(window.location.pathname + window.location.search).toBe(returnPath);
    expect(useAppStore.getState().token).toBe('renewed');
    expectNoPurchase(request);
  });

  it.each([401, 200])('ignores a stale %s after the authenticated learner changes', async httpStatus => {
    let finish!: () => void;
    const request = adapter(config => new Promise((resolve, reject) => {
      finish = () => httpStatus === 401 ? reject(fail(config, 401)) : resolve(ok(config, learner));
    }));
    render(<App />);
    await waitFor(() => expect(finish).toBeTypeOf('function'));
    act(() => useAppStore.getState().setAuth('new-token', { ...learner, id: 22 }));
    await act(async () => finish());
    expect(useAppStore.getState()).toMatchObject({ token: 'new-token', user: { id: 22 } });
    expectNoPurchase(request);
  });

  it('does not sign out a new learner when the previous receipt request returns 401', async () => {
    let failOldOrder!: () => void;
    const request = adapter(async config => ok(config, learner), undefined,
      config => new Promise((_, reject) => { failOldOrder = () => reject(fail(config, 401)); }));
    render(<App />);
    await waitFor(() => expect(failOldOrder).toBeTypeOf('function'));
    act(() => useAppStore.getState().setAuth('new-token', { ...learner, id: 22 }));
    await act(async () => failOldOrder());
    expect(useAppStore.getState()).toMatchObject({ token: 'new-token', user: { id: 22 } });
    expect(await screen.findByText(/Could not verify this order/)).toBeInTheDocument();
    expect(screen.queryByText(/^Pass active/)).not.toBeInTheDocument();
    expectNoPurchase(request);
  });
});
