import { expect, mock, test } from 'claude-code/testing'
import type { On } from 'claude-code'
import { POLL_MS } from './register'

const start = { cwd: '/', surface: 'terminal', isInteractive: true } as const

// Stands for the engine: the environment, the jobs folder, and what the mod shows.
function engine(on: On, files: Record<string, object>, extraDirs: string[] = []) {
  const seen = { toasts: [] as string[], status: undefined as string | undefined }
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('env.get', (_, e) => ({ value: ({ HOME: '/home/me' } as Record<string, string>)[e.name] }))
  on('session.id', () => ({ value: 'own-session' }))
  on('fs.exists', () => ({ value: true }))
  on('fs.list', () => ({
    value: [...Object.keys(files), ...extraDirs].map(name => ({ name, kind: 'dir', size: 0, mtimeMs: 0, isLink: false })),
  }))
  on('fs.read', (_, e) => {
    // the engine may hand the path normalized for the host (drive, backslashes)
    const id = /jobs[\\/]([^\\/]+)[\\/]state\.json$/.exec(e.path)?.[1] ?? ''
    if (!files[id]) throw new Error('ENOENT')
    return { value: JSON.stringify(files[id]) }
  })
  on('ui.toast', (_, e) => {
    seen.toasts.push(e.text)
    return { value: undefined }
  })
  on('ui.status', (_, e) => {
    seen.status = e.text
    return { value: undefined }
  })
  return seen
}

test('a session that turns blocked raises a toast and the waiting count', async ($, on) => {
  const clock = mock.clock(on)
  const files: Record<string, object> = {
    a: { sessionId: 'a-id', name: 'fix-login', state: 'working' },
    own: { sessionId: 'own-session', name: 'me', state: 'working' },
  }
  const seen = engine(on, files)
  await $.session.start(start)
  expect(seen.toasts).toEqual([])
  expect(seen.status).toBeUndefined()

  files.a = { sessionId: 'a-id', name: 'fix-login', state: 'blocked' }
  await clock.advance(POLL_MS)
  expect(seen.toasts).toEqual(['⚑ fix-login: working → blocked'])
  expect(seen.status).toBe('⚑ 1 session waiting')
})

test('going back to working is quiet and clears the count', async ($, on) => {
  const clock = mock.clock(on)
  const files: Record<string, object> = { a: { sessionId: 'a-id', name: 'fix-login', state: 'blocked' } }
  const seen = engine(on, files)
  await $.session.start(start)
  expect(seen.toasts).toEqual([])
  expect(seen.status).toBe('⚑ 1 session waiting')

  files.a = { sessionId: 'a-id', name: 'fix-login', state: 'working' }
  await clock.advance(POLL_MS)
  expect(seen.toasts).toEqual([])
  expect(seen.status).toBeUndefined()
})

test('the own session never raises a toast', async ($, on) => {
  const clock = mock.clock(on)
  const files: Record<string, object> = { own: { sessionId: 'own-session', name: 'me', state: 'working' } }
  const seen = engine(on, files)
  await $.session.start(start)
  files.own = { sessionId: 'own-session', name: 'me', state: 'done' }
  await clock.advance(POLL_MS)
  expect(seen.toasts).toEqual([])
})

test('a new session that shows up done is announced as new', async ($, on) => {
  const clock = mock.clock(on)
  const files: Record<string, object> = {}
  const seen = engine(on, files)
  await $.session.start(start)
  files.b = { sessionId: 'b-id', name: 'docs', state: 'done' }
  await clock.advance(POLL_MS)
  expect(seen.toasts).toEqual(['⚑ docs: new → done'])
})

test('a folder without state.json is skipped', async ($, on) => {
  mock.clock(on)
  const seen = engine(on, { a: { sessionId: 'a-id', name: 'x', state: 'blocked' } }, ['empty'])
  await $.session.start(start)
  expect(seen.status).toBe('⚑ 1 session waiting')
})
