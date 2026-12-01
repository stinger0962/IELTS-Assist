import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import '../i18n';
import i18n from '../i18n';
import { api } from '../api';
import Practice from '../pages/Practice';
import { useAppStore } from '../store';
import fixtures from './fixtures/fullMockRenderer.json';
import type { AxiosResponse } from 'axios';

const locked = {
  enabled: true, status: 'none', expires_at: null, writing_reviews_remaining: 1, full_mock_access: false,
};
const active = { ...locked, status: 'active', full_mock_access: true };
const reply = (data: unknown) => ({ data }) as AxiosResponse;
const reading = { ...fixtures.reading.exercise, meta: { ...fixtures.reading.exercise.meta, topic: 'Seeded Reading fixture' } };
const listening = { ...fixtures.listening.exercise, meta: { ...fixtures.listening.exercise.meta, topic: 'Seeded Listening fixture' } };

function deferred() {
  let resolve!: (value: AxiosResponse) => void;
  const pending = new Promise<AxiosResponse>(r => { resolve = r; });
  return { pending, resolve };
}

function openExam(skill = 'reading') {
  render(<MemoryRouter initialEntries={['/practice?skill=' + skill]}><Practice /></MemoryRouter>);
  fireEvent.click(screen.getByRole('button', { name: 'Exam' }));
}

beforeEach(async () => {
  await i18n.changeLanguage('en');
  useAppStore.setState({ token: 'learner-token', user: {
    id: 11, email: 'learner@example.test', username: 'learner', role: 'free', target_band: 7,
    preferred_language: 'en', created_at: '2026-01-01',
  } });
  vi.spyOn(api, 'post').mockResolvedValue(reply({}));
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {});
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe('Study Pass mock inventory on actual Practice', () => {
  it('refreshes both scoped inventories when a preexisting tab gains access on focus', async () => {
    let access = locked;
    const oldReading = deferred();
    const get = vi.spyOn(api, 'get').mockImplementation(async path => {
      if (path === '/study-pass') return reply(access);
      if (path === '/generate/daily-reading') {
        return access.full_mock_access ? reply({ practices: [reading] }) : oldReading.pending;
      }
      if (path === '/generate/daily-listening') {
        return reply({ practices: access.full_mock_access ? [listening] : [] });
      }
      return reply({ practices: [] });
    });
    const count = (path: string) => get.mock.calls.filter(([url]) => url === path).length;
    openExam();
    expect(await screen.findByText(/full-length IELTS exam simulations are a VIP feature/i)).toBeVisible();
    await waitFor(() => expect(count('/generate/daily-reading')).toBe(1));
    expect(count('/generate/daily-listening')).toBe(1);
    access = active;
    act(() => window.dispatchEvent(new Event('focus')));
    expect(await screen.findByText(/Seeded Reading fixture/)).toBeVisible();
    await act(async () => oldReading.resolve(reply({ practices: [] })));
    expect(screen.getByText(/Seeded Reading fixture/)).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'Listening Practice' }));
    expect(await screen.findByText(/Seeded Listening fixture/)).toBeVisible();
    act(() => window.dispatchEvent(new Event('focus')));
    await waitFor(() => expect(count('/study-pass')).toBe(3));
    expect(count('/generate/daily-reading')).toBe(2);
    expect(count('/generate/daily-listening')).toBe(2);
    expect(count('/generate/daily-writing')).toBe(1);
    expect(count('/generate/daily-grammar')).toBe(1);
    expect(count('/generate/daily-speaking')).toBe(1);
    fireEvent.click(screen.getByRole('button', { name: 'Reading Practice' }));
    fireEvent.click(screen.getByText(/Seeded Reading fixture/));
    expect(await screen.findByRole('button', { name: 'Start Exam' })).toBeVisible();
  });

  it.each(['reading', 'listening'])('waits for the first entitled %s read, then shows a genuine empty result', async skill => {
    const pending = deferred();
    const get = vi.spyOn(api, 'get').mockImplementation(async path => {
      if (path === '/study-pass') return reply(active);
      if (path === '/generate/daily-' + skill) return pending.pending;
      return reply({ practices: [] });
    });
    openExam(skill);
    expect(await screen.findByText('Loading full tests…')).toBeVisible();
    expect(screen.queryByText(/No full tests available yet/)).not.toBeInTheDocument();
    await act(async () => pending.resolve(reply({ practices: [] })));
    expect(await screen.findByText(/No full tests available yet/)).toBeVisible();
    expect(screen.queryByText('Loading full tests…')).not.toBeInTheDocument();
    expect(get.mock.calls.filter(([url]) => url === '/generate/daily-' + skill)).toHaveLength(1);
  });

  it('provides a scoped retry instead of claiming failed inventory is empty', async () => {
    let retry = false;
    const get = vi.spyOn(api, 'get').mockImplementation(async path => {
      if (path === '/study-pass') return reply(active);
      if (path === '/generate/daily-reading') {
        if (retry) return reply({ practices: [reading] });
        throw new Error('offline');
      }
      return reply({ practices: [] });
    });
    openExam();
    expect(await screen.findByText('Could not load full tests.')).toBeVisible();
    expect(screen.queryByText(/No full tests available yet/)).not.toBeInTheDocument();
    retry = true;
    fireEvent.click(screen.getByRole('button', { name: 'Retry loading full tests' }));
    expect(await screen.findByText(/Seeded Reading fixture/)).toBeVisible();
    expect(get.mock.calls.filter(([url]) => url === '/generate/daily-listening')).toHaveLength(1);
  });
});
