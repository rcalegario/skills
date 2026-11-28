import type { Register } from 'claude-code'

// Each background session of `claude agents` keeps <config>/jobs/<id>/state.json,
// with its `state` (working, blocked, done, ...) and `name`. This mod polls them
// and tells the person, inside whatever session they are in, when another one
// needs a look: a toast on each change to a state other than `working`, and a
// status line entry while any session waits for them (`blocked`).

export const POLL_MS = 5000
const QUIET_STATES = new Set(['working'])

type Job = { state: string; name: string }

export const register: Register = on => {
  let timer: { cancel: () => void } | undefined

  on('session.start', async ($, e, next) => {
    const result = await next(e)

    const configDir = await (async () => {
      const explicit = (await $.env.get('CLAUDE_CONFIG_DIR')) as string | undefined
      if (explicit) return explicit
      const home = ((await $.env.get('HOME')) ?? (await $.env.get('USERPROFILE'))) as string | undefined
      return home ? `${home}/.claude` : undefined
    })()
    if (!configDir) {
      $.ui.toast(`${$.plugin.name}: neither HOME nor USERPROFILE is set, so the sessions cannot be found`)
      return result
    }
    const jobsDir = `${configDir}/jobs`
    const ownId = await $.session.id()

    const readJobs = async (): Promise<Map<string, Job>> => {
      const jobs = new Map<string, Job>()
      if (!(await $.fs.exists(jobsDir))) return jobs
      for (const entry of await $.fs.list(jobsDir)) {
        if (entry.kind !== 'dir') continue
        try {
          const raw = JSON.parse((await $.fs.read(`${jobsDir}/${entry.name}/state.json`)) as string)
          if (raw.sessionId === ownId) continue
          jobs.set(entry.name, { state: String(raw.state ?? '?'), name: String(raw.name ?? entry.name) })
        } catch {
          // no state.json yet, or read mid-write: the next tick tries again
        }
      }
      return jobs
    }

    let known: Map<string, Job> | undefined
    const tick = async () => {
      const jobs = await readJobs()
      if (known) {
        for (const [id, job] of jobs) {
          const before = known.get(id)?.state
          if (before === job.state || QUIET_STATES.has(job.state)) continue
          $.ui.toast(`⚑ ${job.name}: ${before ?? 'new'} → ${job.state}`, { timeoutMs: 10000 })
        }
      }
      known = jobs
      const waiting = [...jobs.values()].filter(j => j.state === 'blocked').length
      $.ui.status(waiting ? `⚑ ${waiting} session${waiting > 1 ? 's' : ''} waiting` : undefined)
    }

    timer?.cancel()
    await tick()
    timer = $.clock.every(POLL_MS, () => void tick().catch(() => {}))

    return result
  })
}
