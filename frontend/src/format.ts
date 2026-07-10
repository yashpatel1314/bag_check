export function fmtBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  const units = ['KiB', 'MiB', 'GiB', 'TiB']
  let value = bytes / 1024
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value.toFixed(value >= 100 ? 0 : 1)} ${units[unit]}`
}

export function fmtHz(hz: number | null): string {
  if (hz === null) return '—'
  if (hz >= 100) return `${hz.toFixed(0)} Hz`
  if (hz >= 1) return `${hz.toFixed(1)} Hz`
  return `${hz.toFixed(3)} Hz`
}

export function fmtSeconds(s: number | null): string {
  if (s === null) return '—'
  if (s >= 60) {
    const m = Math.floor(s / 60)
    return `${m}m ${(s - m * 60).toFixed(0)}s`
  }
  if (s >= 1) return `${s.toFixed(2)} s`
  return `${(s * 1000).toFixed(1)} ms`
}

/** Nanoseconds since epoch -> seconds relative to bag start. */
export function relSeconds(t: number, bagStart: number): number {
  return (t - bagStart) / 1e9
}

export function fmtRel(t: number, bagStart: number): string {
  return `${relSeconds(t, bagStart).toFixed(3)} s`
}

export function fmtWallClock(nsEpoch: number): string {
  return new Date(nsEpoch / 1e6).toLocaleString()
}

export function fmtNumber(v: number): string {
  if (!Number.isFinite(v)) return String(v)
  if (Number.isInteger(v) && Math.abs(v) < 1e15) return String(v)
  return v.toPrecision(6).replace(/\.?0+$/, '')
}
