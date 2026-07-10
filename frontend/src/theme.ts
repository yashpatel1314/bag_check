// Validated dark-surface palette (see repo docs: colors chosen for the dark
// chart surface and stable per-series assignment — never reassigned by rank).

export const SERIES_COLORS = [
  '#3987e5', // blue
  '#199e70', // aqua
  '#c98500', // yellow
  '#008300', // green
  '#9085e9', // violet
  '#e66767', // red
  '#d55181', // magenta
  '#d95926', // orange
] as const

export const MAX_SERIES = SERIES_COLORS.length

// Status colors are reserved for anomaly severity, never used as series hues.
export const SEVERITY_COLORS: Record<string, string> = {
  error: '#d03b3b',
  warning: '#fab219',
  info: '#898781',
}

export const SEVERITY_ICONS: Record<string, string> = {
  error: '✖',
  warning: '▲',
  info: 'ℹ',
}

export const CHART = {
  surface: '#1a1a19',
  grid: '#2c2c2a',
  axis: '#383835',
  muted: '#898781',
  ink: '#ffffff',
}
