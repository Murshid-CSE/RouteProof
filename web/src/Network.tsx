import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent } from 'react'
import cytoscape, { type Core } from 'cytoscape'
import {
  ArrowLeftRight,
  ChevronDown,
  Focus,
  Maximize2,
  Minimize2,
  Minus,
  Monitor,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Server,
  SkipBack,
  SkipForward,
  Workflow,
} from 'lucide-react'
import { availablePorts, type Device, type Failure, type Topology, type Result } from './model'

type Props = {
  topology: Topology
  check?: Result
  failure?: Failure
  inspect: (device: Device) => void
  graph: () => void
  onMove?: (positions: Record<string, { x: number; y: number }>) => void
}

// x and y are logical grid positions. Narrow screens rotate the whole layout
// so the same route can be followed from top to bottom without tiny labels.
function positionGraph(cy: Core, devices: Device[]) {
  cy.resize()
  if (cy.width() < 1 || cy.height() < 1) return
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

export default function Network({ topology, check, failure, inspect, graph, onMove }: Props) {
  const canvas = useRef<HTMLDivElement>(null)
  const nodes = useRef<HTMLDivElement>(null)
  const instance = useRef<Core | null>(null)
  const [expanded, expand] = useState(false)
  const [direction, setDirection] = useState<'forward' | 'reverse'>('forward')
  const [dependency, setDependency] = useState('main')
  const [step, setStep] = useState<number | null>(null)
  const [playing, setPlaying] = useState(false)
  const drag = useRef<{ id: string; x: number; y: number; moved: boolean } | null>(null)
  const suppressClick = useRef(false)
  const dependencyTraces = check?.dependency_paths ?? []
  const trace =
    dependencyTraces.find((item) => `${item.destination}:${item.service}` === dependency) ?? check
  const reverse = direction === 'reverse' && !!trace?.reverse.length
  const path = reverse ? trace?.reverse : trace?.forward
  const links = reverse ? trace?.reverse_links : trace?.forward_links
  const directionReason = reverse ? trace?.reverse_reason : trace?.forward_reason
  const expectedDeny = trace === check && !reverse && check?.expect === 'deny' && check.passed
  // Legacy saved reports may not contain direction-specific status.
  const failed =
    !!trace && (directionReason != null ? !!directionReason && !expectedDeny : !trace.passed)
  const completed =
    directionReason === ''
      ? (reverse ? 'Reply delivered.' : 'Request delivered.') +
        (!trace?.passed && trace?.reason ? ` Requirement: ${trace.reason}` : '')
      : directionReason
        ? (reverse ? 'Return path failed. ' : '') + directionReason
        : reverse || !trace?.reverse.length
          ? (trace?.reason ?? 'End of path')
          : 'Request path complete. Switch to the return path to inspect replies.'
  const shownPath = step === null ? path : path?.slice(0, step + 1)
  const shownLinks = step === null ? links : links?.slice(0, step)
  const route = new Set(shownPath)
  const lastStep = Math.max(0, (path?.length ?? 1) - 1)

  useEffect(() => {
    setStep(null)
    setPlaying(false)
  }, [check?.id, topology, direction, dependency])
  useEffect(() => {
    setDependency('main')
    setDirection('forward')
  }, [check?.id, topology])
  useEffect(() => {
    if (!playing || step === null) return
    if (step >= lastStep) {
      setPlaying(false)
      return
    }
    const timer = window.setTimeout(() => setStep(step + 1), 800)
    return () => window.clearTimeout(timer)
  }, [playing, step, lastStep])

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
    cy.on('pan zoom position', sync)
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
      shownLinks?.forEach((id, i) => {
        const edge = cy.getElementById('link:' + id)
        const forward = edge.data('source') === path?.[i]
        edge.addClass('active ' + (forward ? 'out' : 'in') + (failed ? ' impact' : ''))
      })
    })
  }, [topology, path, shownLinks, failed])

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
  function move(event: PointerEvent<HTMLButtonElement>) {
    const active = drag.current
    const cy = instance.current
    if (!active || !cy || !onMove) return
    if (!active.moved && Math.hypot(event.clientX - active.x, event.clientY - active.y) < 5) return
    active.moved = true
    const box = canvas.current!.getBoundingClientRect()
    cy.getElementById(active.id).renderedPosition({
      x: Math.max(30, Math.min(box.width - 30, event.clientX - box.left)),
      y: Math.max(30, Math.min(box.height - 30, event.clientY - box.top)),
    })
  }
  function finishDrag() {
    const active = drag.current
    drag.current = null
    const cy = instance.current
    if (!active?.moved || !cy || !onMove) return
    suppressClick.current = true
    const tall = cy.width() < 570
    const positions = Object.fromEntries(
      topology.devices.map((device) => {
        const { x, y } = cy.getElementById(device.id).position()
        return [device.id, { x: (tall ? y : x) / 100, y: (tall ? x : y) / 100 }]
      }),
    )
    onMove(positions)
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
            {topology.devices.length} devices <span>·</span> {topology.links.length} links{' '}
            {onMove && '· Drag devices to arrange'}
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
      <div className={'stage' + (onMove ? ' editableGraph' : '')}>
        <div className="canvas" ref={canvas} />
        <div className="nodes" ref={nodes}>
          {topology.devices.map((d) => {
            const server = d.services.length > 0 || d.id === serverId
            const impact =
              failed &&
              (d.id === check?.source || d.id === trace?.destination || path?.at(-1) === d.id)
            const type = server ? 'server' : d.kind
            return (
              <button
                key={d.id}
                className={
                  'device ' +
                  type +
                  (route.has(d.id) ? ' member' : '') +
                  (step !== null && path?.[step] === d.id ? ' packetNode' : '') +
                  (!d.up ? ' down' : '') +
                  (impact ? ' affected' : '')
                }
                title={d.label + ' · ' + type + ' · ' + (d.up ? 'Up' : 'Down')}
                aria-label={'Inspect ' + d.label + ', ' + type + ', ' + (d.up ? 'up' : 'down')}
                onPointerDown={
                  onMove
                    ? (event) => {
                        suppressClick.current = false
                        drag.current = {
                          id: d.id,
                          x: event.clientX,
                          y: event.clientY,
                          moved: false,
                        }
                        event.currentTarget.setPointerCapture(event.pointerId)
                      }
                    : undefined
                }
                onPointerMove={onMove ? move : undefined}
                onPointerUp={onMove ? finishDrag : undefined}
                onPointerCancel={onMove ? finishDrag : undefined}
                onClick={() => {
                  if (!suppressClick.current) inspect(d)
                  suppressClick.current = false
                }}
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
            {expectedDeny ? 'Policy denied' : failed ? 'Affected path' : 'Selected path'}
          </span>
        </div>
      </div>
      {!onMove && (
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
                <option value="reverse" disabled={!trace?.reverse.length}>
                  Return path
                </option>
              </select>
              <ChevronDown size={14} />
            </label>
            {!!dependencyTraces.length && (
              <label className="direction">
                <select
                  aria-label="Trace subject"
                  value={dependency}
                  onChange={(e) => {
                    setDependency(e.target.value)
                    setDirection('forward')
                  }}
                >
                  <option value="main">Application</option>
                  {dependencyTraces.map((item) => (
                    <option
                      key={`${item.destination}:${item.service}`}
                      value={`${item.destination}:${item.service}`}
                    >
                      {componentName(item.destination)} · {item.service.toUpperCase()}
                    </option>
                  ))}
                </select>
                <ChevronDown size={14} />
              </label>
            )}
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
      )}
      {!!path?.length && (
        <div className="playback">
          <div className="inline playbackControls">
            <button
              className="icon"
              title="Restart packet trace"
              aria-label="Restart packet trace"
              onClick={() => {
                setStep(0)
                setPlaying(false)
              }}
            >
              <RotateCcw />
            </button>
            <button
              className="icon"
              title="Previous hop"
              aria-label="Previous hop"
              disabled={step === null || step === 0}
              onClick={() => {
                setPlaying(false)
                setStep(Math.max(0, (step ?? 0) - 1))
              }}
            >
              <SkipBack />
            </button>
            <button
              className="primary playbackPlay"
              aria-label={playing ? 'Pause packet trace' : 'Play packet trace'}
              onClick={() => {
                if (playing) setPlaying(false)
                else {
                  if (step === null || step >= lastStep) setStep(0)
                  setPlaying(true)
                }
              }}
            >
              {playing ? <Pause size={15} /> : <Play size={15} />}
              {playing ? 'Pause' : 'Play packet'}
            </button>
            <button
              className="icon"
              title="Next hop"
              aria-label="Next hop"
              disabled={step !== null && step >= lastStep}
              onClick={() => {
                setPlaying(false)
                setStep(step === null ? 0 : Math.min(lastStep, step + 1))
              }}
            >
              <SkipForward />
            </button>
          </div>
          <p className="playbackText" aria-live="polite">
            {step === null
              ? 'Replay the selected packet path hop by hop.'
              : step === lastStep
                ? completed
                : 'Hop ' + (step + 1) + '/' + path.length + ' · ' + componentName(path[step])}
          </p>
        </div>
      )}
    </section>
  )
}
