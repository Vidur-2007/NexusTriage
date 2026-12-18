/**
 * F29 offline storage: one small IndexedDB database ("nexus-offline") with a key-value store for the
 * cached rules/config and an auto-numbered outbox. Falls back to memory where IndexedDB is missing
 * (tests, private windows), so callers never branch. Owner: L1 (01-LAPTOP-1-SPEC.md F29).
 */
const DB_NAME = 'nexus-offline'
type StoreName = 'cache' | 'outbox'

const memory: Record<StoreName, Map<IDBValidKey, unknown>> = { cache: new Map(), outbox: new Map() }
let nextId = 1
let opening: Promise<IDBDatabase | null> | undefined

function open(): Promise<IDBDatabase | null> {
  if (typeof indexedDB === 'undefined') return Promise.resolve(null)
  opening ??= new Promise((resolve) => {
    const req = indexedDB.open(DB_NAME, 1)
    req.onupgradeneeded = () => {
      req.result.createObjectStore('cache')
      req.result.createObjectStore('outbox', { keyPath: 'id', autoIncrement: true })
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => resolve(null)
  })
  return opening
}

function run<T>(name: StoreName, mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest): Promise<T> {
  return open().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        if (!db) return reject(new Error('no IndexedDB'))
        const req = fn(db.transaction(name, mode).objectStore(name))
        req.onsuccess = () => resolve(req.result as T)
        req.onerror = () => reject(req.error ?? new Error('IndexedDB request failed'))
      }),
  )
}

const hasIdb = async () => (await open()) != null

export async function cacheGet<T>(key: string): Promise<T | undefined> {
  if (!(await hasIdb())) return memory.cache.get(key) as T | undefined
  return run<T | undefined>('cache', 'readonly', (s) => s.get(key))
}

export async function cachePut(key: string, value: unknown): Promise<void> {
  if (!(await hasIdb())) return void memory.cache.set(key, value)
  await run('cache', 'readwrite', (s) => s.put(value, key))
}

/** Adds a row and returns its id (ids only grow, so id order is entry order). */
export async function outboxAdd<T extends object>(row: T): Promise<number> {
  if (!(await hasIdb())) {
    const id = nextId++
    memory.outbox.set(id, { ...row, id })
    return id
  }
  return run<number>('outbox', 'readwrite', (s) => s.add(row))
}

export async function outboxAll<T>(): Promise<T[]> {
  if (!(await hasIdb())) return [...memory.outbox.entries()].sort(([a], [b]) => Number(a) - Number(b)).map(([, v]) => v as T)
  return run<T[]>('outbox', 'readonly', (s) => s.getAll())
}

export async function outboxDelete(id: number): Promise<void> {
  if (!(await hasIdb())) return void memory.outbox.delete(id)
  await run('outbox', 'readwrite', (s) => s.delete(id))
}

/** Test helper: empty the memory fallback. */
export function resetMemoryStore(): void {
  memory.cache.clear()
  memory.outbox.clear()
  nextId = 1
}
