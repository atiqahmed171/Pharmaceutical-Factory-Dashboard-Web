import type { Register } from 'claude-code'
import { DATA } from './data'

const PANE = 'pharma-dashboard'
const TITLE = 'Pharma dashboard'
const LIVE = 'https://claude.ai/artifact/VyX8KDLM46rGuk7uALRhc4'
const COLORS: Record<string, string> = {
  'Civil & Structural': '#257de0',
  Architectural: '#f47230',
  Electrical: '#00b894',
  Mechanical: '#f2a600',
  'Equipment & Conveying': '#ee7fac',
  'General Requirements': '#008a17',
}

const sar = (v: number) => `SAR ${Math.round(v).toLocaleString('en-US')}`
const signed = (v: number) => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(Math.round(v)).toLocaleString('en-US')
const pct = (a: number, b: number) => `${((a / b) * 100).toFixed(1)}%`
const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;')

function chartSvg(): string {
  const rows = [...DATA.disciplines].sort((a, b) => b.selling - a.selling)
  const max = Math.max(...rows.map(r => r.selling))
  const W = 460, rowH = 30, left = 160, barW = W - left - 70
  const bars = rows.map((r, i) => {
    const y = i * rowH + 6
    const w = Math.max(2, (r.selling / max) * barW)
    return `<rect x="${left - 150}" y="${y + 5}" width="10" height="10" rx="2" fill="${COLORS[r.name]}"/>`
      + `<text x="${left - 134}" y="${y + 14}" font-size="12" fill="#444" font-family="system-ui,sans-serif">${esc(r.name)}</text>`
      + `<rect x="${left}" y="${y}" width="${w}" height="20" rx="4" fill="${COLORS[r.name]}"/>`
      + `<text x="${left + w + 6}" y="${y + 14}" font-size="11.5" fill="#444" font-family="system-ui,sans-serif">${(r.selling / 1e6).toFixed(1)}M</text>`
  }).join('')
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${rows.length * rowH + 10}" viewBox="0 0 ${W} ${rows.length * rowH + 10}">${bars}</svg>`
}

function textBar(v: number, max: number, width: number) {
  const n = Math.max(1, Math.round((v / max) * width))
  return '█'.repeat(n)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'pharma-dashboard', description: 'Open the pharmaceutical plant project dashboard in a pane' })
    void $.ui.open({ id: PANE, title: TITLE })
    return next(e)
  })

  on('command.run', { command: 'pharma-dashboard' }, async $ => {
    await $.ui.open({ id: PANE, title: TITLE })
    return { text: 'Pharma dashboard pane opened.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const el = $.ui.resolve(e) as Record<string, any>
    const { Box, Text, Link } = el
    const Svg = el.Svg
    const isWidget = e.props.placement === 'widget'
    const over = DATA.estDays - DATA.specDays

    if (isWidget) {
      return (
        <Box flexDirection="column">
          <Text bold>{sar(DATA.selling)}</Text>
          <Text dimColor>Selling price · net adj. {signed(DATA.tadNet)}</Text>
        </Box>
      )
    }

    const cols = Math.max(20, (e.props.bodyColumns ?? 60) - 32)
    const max = Math.max(...DATA.disciplines.map(d => d.selling))
    return (
      <Box flexDirection="column" gap={1}>
        <Box flexDirection="column">
          <Text bold>{DATA.project}</Text>
          <Text dimColor>{DATA.client} · {DATA.location} · Tender {DATA.tender} · sample data</Text>
        </Box>

        <Box flexDirection="column">
          <Text bold>Cost summary</Text>
          <Text>Selling price   {sar(DATA.selling)}</Text>
          <Text>Direct cost     {sar(DATA.direct)}</Text>
          <Text>Overhead        {sar(DATA.indirect)}  ({pct(DATA.indirect, DATA.direct)} of direct)</Text>
          <Text>Profit          {sar(DATA.profit)}  ({pct(DATA.profit, DATA.direct + DATA.indirect)})</Text>
          <Text>Man-hours       {DATA.manhours.toLocaleString('en-US')}</Text>
          <Text color={over > 0 ? 'red' : 'green'}>Duration        {DATA.estDays} est. vs {DATA.specDays} specified days ({over > 0 ? `over by ${over}` : `within by ${-over}`})</Text>
        </Box>

        <Box flexDirection="column">
          <Text bold>Selling price by discipline</Text>
          {Svg
            ? <Svg source={chartSvg()} alt={DATA.disciplines.map(d => `${d.name} ${sar(d.selling)}`).join('; ')} />
            : DATA.disciplines.map(d => (
              <Text>
                <Text color={COLORS[d.name]}>{textBar(d.selling, max, cols)}</Text> {d.name} {(d.selling / 1e6).toFixed(1)}M
              </Text>
            ))}
        </Box>

        <Box flexDirection="column">
          <Text bold>Tender adjustment</Text>
          <Text color="red">Additions   {signed(DATA.tadAdd)}</Text>
          <Text color="green">Omissions   {signed(DATA.tadOmit)}</Text>
          <Text bold>Net         {signed(DATA.tadNet)}</Text>
        </Box>

        <Box flexDirection="column">
          <Text bold>Watch list</Text>
          <Text>Long lead: {DATA.longLead.critical} of {DATA.longLead.total} items at 12+ weeks</Text>
          <Text>Brands: {DATA.brands.compliant} compliant, {DATA.brands.deviation} deviations of {DATA.brands.total}</Text>
          <Text>Value engineering: {DATA.veCount} proposals, est. saving {sar(DATA.veSaving)}</Text>
        </Box>

        <Link href={LIVE} label="Open the full interactive dashboard" />
      </Box>
    )
  })
}
