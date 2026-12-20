import { useLayoutEffect, useRef, useState } from 'react'
import cytoscape, { type Core } from 'cytoscape'
import {
  ArrowLeftRight,
  ChevronDown,
  Focus,
  Maximize2,
  Minimize2,
  Minus,
  Monitor,
  Plus,
  Server,
  Workflow,
} from 'lucide-react'
import { availablePorts, type Device, type Failure, type Topology, type Result } from './model'

type Props = {
  topology: Topology
  check?: Result
  failure?: Failure
  inspect: (device: Device) => void
  graph: () => void
}

// x and y are logical grid positions. Narrow screens rotate the whole layout
// so the same route can be followed from top to bottom without tiny labels.
function positionGraph(cy: Core, devices: Device[]) {
  cy.resize()
  const tall = cy.width() < 570
  const width = tall ? cy.height() : cy.width()
  const height = tall ? cy.width() : cy.height()
  const cols = Math.ceil(Math.sqrt((devices.length * width) / height))
  const positioned = devices.every((d) => d.x !== null && d.y !== null)
  const xs = devices.map((d, i) => (positioned ? d.x! : i % cols))
  const ys = devices.map((d, i) => (positioned ? d.y! : Math.floor(i / cols)))
  const left = Math.min(...xs),
    top = Math.min(...ys)
  const spanX = Math.max(...xs) - left,
    spanY = Math.max(...ys) - top
  const stepX = Math.max(tall ? 86 : 94, (width - 132) / (spanX || 1))
  const stepY = Math.max(tall ? 93 : 98, (height - 158) / (spanY || 1))
  const zoom = Math.min(1, width / (spanX * stepX + 112), height / (spanY * stepY + 130))
  cy.batch(() => {
    devices.forEach((d, i) => {
      const x = (xs[i] - left - spanX / 2) * stepX,
        y = (ys[i] - top - spanY / 2) * stepY
      cy.getElementById(d.id).position(tall ? { x: y, y: x } : { x, y })
    })
    cy.viewport({ zoom, pan: { x: cy.width() / 2, y: cy.height() / 2 - 12 } })
  })
}

function build(container: HTMLElement, topology: Topology) {
  const ports = availablePorts(topology)
  return cytoscape({
    container,
    elements: [
      ...topology.devices.map(({ id }) => ({ data: { id } })),
      ...topology.links.map((l) => ({
        data: { id: 'link:' + l.id, source: l.a.split(':')[0], target: l.b.split(':')[0] },
        classes: l.up && ports.has(l.a) && ports.has(l.b) ? '' : 'offline',
      })),
    ],
    layout: { name: 'preset' },
    minZoom: 0.001,
    maxZoom: 3,
    userZoomingEnabled: false,
    autoungrabify: true,
    autounselectify: true,
    boxSelectionEnabled: false,
    style: [
      { selector: 'node', style: { width: 46, height: 46, 'background-opacity': 0 } },
      {
        selector: 'edge',
        style: {
          width: 2.3,
          'curve-style': 'bezier',
          'control-point-step-size': 92,
          'line-color': '#b5c2d4',
          'line-cap': 'round',
        },
      },
      {
        selector: 'edge.active',
        style: {
          width: 3.1,
          'line-color': '#5648e8',
          'mid-target-arrow-color': '#5648e8',
          'mid-source-arrow-color': '#5648e8',
          'arrow-scale': 0.88,
        },
      },
      { selector: 'edge.out', style: { 'mid-target-arrow-shape': 'triangle' } },
      { selector: 'edge.in', style: { 'mid-source-arrow-shape': 'triangle' } },
      {
        selector: 'edge.impact',
        style: {
          'line-color': '#d63c50',
          'mid-target-arrow-color': '#d63c50',
          'mid-source-arrow-color': '#d63c50',
        },
      },
      {
        selector: 'edge.offline',
        style: { 'line-style': 'dashed', 'line-color': '#d63c50', width: 2.5 },
      },
    ],
  })
}

function Glyph({ device, server }: { device: Device; server: boolean }) {
  if (device.kind === 'router')
    return (
      <svg
        viewBox="0 0 28 28"
        aria-hidden="true"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
        strokeWidth="2.3"
      >
        <path d="M4 4l7 7m-6 0h6V5M24 24l-7-7m6 0h-6v6M17 11l7-7m-6 0h6v6M11 17l-7 7m0-6v6h6" />
      </svg>
    )
  if (device.kind === 'switch')
    return (
      <svg
        viewBox="0 0 28 28"
        aria-hidden="true"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
        strokeWidth="2"
      >
        <path d="M4 10h20M20 6l4 4-4 4M24 18H4m4-4-4 4 4 4" />
      </svg>
    )
  return server ? <Server /> : <Monitor />
}

export default function Network({ topology, check, failure, inspect, graph }: Props) {
  const canvas = useRef<HTMLDivElement>(null)
  const nodes = useRef<HTMLDivElement>(null)
  const instance = useRef<Core | null>(null)
  const [expanded, expand] = useState(false)
  const [direction, setDirection] = useState<'forward' | 'reverse'>('forward')
  const reverse = direction === 'reverse' && !!check?.reverse.length
  const path = reverse ? check?.reverse : check?.forward
  const links = reverse ? check?.reverse_links : check?.forward_links
  const failed = check && !check.passed
  const route = new Set(path)

  useLayoutEffect(() => {
    const cy = build(canvas.current!, topology)
    instance.current = cy
    // HTML buttons stay focusable and keep their accessible names even though
    // the edges, viewport and coordinates belong to Cytoscape.
    const sync = () => {
      const buttons = nodes.current?.children
      if (!buttons) return
      topology.devices.forEach(({ id }, i) => {
        const p = cy.getElementById(id).renderedPosition()
        const button = buttons[i] as HTMLElement
        button.style.transform = 'translate(' + p.x + 'px,' + p.y + 'px) scale(' + cy.zoom() + ')'
      })
    }
    const fit = () => {
      positionGraph(cy, topology.devices)
      sync()
    }
    cy.on('pan zoom', sync)
    const observer = new ResizeObserver(fit)
    observer.observe(canvas.current!)
    fit()
    return () => {
      observer.disconnect()
      cy.destroy()
      instance.current = null
    }
  }, [topology])

  useLayoutEffect(() => {
    const cy = instance.current!
    cy.batch(() => {
      cy.edges().removeClass('active out in impact')
      links?.forEach((id, i) => {
        const edge = cy.getElementById('link:' + id)
        const forward = edge.data('source') === path?.[i]
        edge.addClass('active ' + (forward ? 'out' : 'in') + (failed ? ' impact' : ''))
      })
    })
  }, [topology, path, links, failed])

  useLayoutEffect(() => {
    if (!expanded) return
    const escape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') expand(false)
    }
    document.addEventListener('keydown', escape)
    return () => document.removeEventListener('keydown', escape)
  }, [expanded])

  function zoom(factor: number) {
    const cy = instance.current!
    cy.zoom({
      level: Math.min(3, Math.max(0.001, cy.zoom() * factor)),
      renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
    })
  }
  const componentName = (id: string) => topology.devices.find((d) => d.id === id)?.label || id
  const serverId = failure?.kind === 'dns' ? failure.target : null
  return (
    <section
      className={'card network' + (expanded ? ' fullscreen' : '')}
      aria-label="Network topology"
    >
      <div className="panelHead">
        <div>
          <h2>Network topology</h2>
          <p className="muted">
            {topology.devices.length} devices <span>·</span> {topology.links.length} links
          </p>
        </div>
        <div className="inline">
          <button className="light graphBtn" onClick={graph}>
            <Workflow size={16} />
            Graph analysis
          </button>
          <button
            className="icon"
            title={expanded ? 'Exit full screen' : 'Full screen'}
            aria-label={expanded ? 'Exit full screen' : 'Full screen'}
            onClick={() => expand(!expanded)}
          >
            {expanded ? <Minimize2 /> : <Maximize2 />}
          </button>
        </div>
      </div>
      <div className="stage">
        <div className="canvas" ref={canvas} />
        <div className="nodes" ref={nodes}>
          {topology.devices.map((d) => {
            const server = d.services.length > 0 || d.id === serverId
            const impact =
              failed &&
              (d.id === check.source || d.id === check.destination || path?.at(-1) === d.id)
            const type = server ? 'server' : d.kind
            return (
              <button
                key={d.id}
                className={
                  'device ' +
                  type +
                  (route.has(d.id) ? ' member' : '') +
                  (!d.up ? ' down' : '') +
                  (impact ? ' affected' : '')
                }
                title={d.label + ' · ' + type + ' · ' + (d.up ? 'Up' : 'Down')}
                aria-label={'Inspect ' + d.label + ', ' + type + ', ' + (d.up ? 'up' : 'down')}
                onClick={() => inspect(d)}
              >
                <span className="glyph">
                  <Glyph device={d} server={server} />
                  <i />
                </span>
                <span className="deviceName">{d.label}</span>
              </button>
            )
          })}
        </div>
        <div className="zoom">
          <button className="icon" aria-label="Zoom in" title="Zoom in" onClick={() => zoom(1.2)}>
            <Plus />
          </button>
          <button
            className="icon"
            aria-label="Zoom out"
            title="Zoom out"
            onClick={() => zoom(1 / 1.2)}
          >
            <Minus />
          </button>
          <button
            className="icon"
            aria-label="Fit network"
            title="Fit network"
            onClick={() => positionGraph(instance.current!, topology.devices)}
          >
            <Focus />
          </button>
        </div>
        <div className="legend">
          <span>
            <i className="dot" />
            Up
          </span>
          <span>
            <i className="dot red" />
            Down
          </span>
          <span>
            <i className={'line' + (failed ? ' red' : '')} />
            {failed ? 'Affected path' : 'Selected path'}
          </span>
        </div>
      </div>
      <footer className="routeBar">
        <div className="inline">
          <ArrowLeftRight size={17} />
          <label className="direction">
            <select
              aria-label="Path direction"
              value={reverse ? 'reverse' : 'forward'}
              onChange={(e) => setDirection(e.target.value as typeof direction)}
            >
              <option value="forward">Forward path</option>
              <option value="reverse" disabled={!check?.reverse.length}>
                Return path
              </option>
            </select>
            <ChevronDown size={14} />
          </label>
        </div>
        <span className="pathText">
          {path?.length
            ? path.map((id, i) => (
                <span key={i}>
                  {i > 0 && <b>→</b>}
                  {componentName(id)}
                </span>
              ))
            : 'Select a policy check to view its path.'}
        </span>
      </footer>
    </section>
  )
}
