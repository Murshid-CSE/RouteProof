import { useEffect, useState, Suspense, lazy } from 'react'
import {
  ArrowDown,
  ArrowUp,
  CircleCheck,
  Code2,
  Download,
  GitCompareArrows,
  Import,
  Link2,
  Network as NetworkIcon,
  Plus,
  Save,
  Trash2,
  Upload,
} from 'lucide-react'
import { download, request } from './api'
import {
  type Device,
  type Topology,
  type Preview,
  type Analysis,
  type PolicyCheck,
  type Dependency,
} from './model'
import { Modal, GraphDetails } from './Inspect'
import coreConfig from '../../examples/core-ios.txt?raw'
const Network = lazy(() => import('./Network'))

type Example = { id: string; label: string }
type Props = {
  draft: Topology
  change: (draft: Topology) => void
  validate: (preview: Preview) => void
  gate: (draft: Topology) => void
  save?: (name: string, draft: Topology) => void
  onBusy: (busy: boolean) => void
}
const id = (prefix: string, ids: string[]) => {
  let index = 1
  while (ids.includes(prefix + index)) index++
  return prefix + index
}
const copy = <T,>(value: T): T => structuredClone(value)
function availableAddress(topology: Topology) {
  const taken = new Set(
    topology.devices.flatMap((d) => d.interfaces.map((p) => p.ip?.split('/')[0])),
  )
  for (let octet = 1; octet <= 254; octet++) {
    if (!taken.has('192.0.2.' + octet)) return '192.0.2.' + octet + '/24'
  }
  throw new Error('The draft address pool is full. Edit the interface in JSON mode.')
}

function ServicesField({
  services,
  change,
}: {
  services: string[]
  change: (services: string[]) => void
}) {
  const [text, setText] = useState(services.join(', '))
  const parse = (value: string) =>
    value
      .split(',')
      .map((part) => part.trim())
      .filter(Boolean)
  const fingerprint = services.join(',')
  useEffect(() => {
    setText((current) => (parse(current).join(',') === fingerprint ? current : services.join(', ')))
  }, [fingerprint])
  return (
    <label>
      Hosted services (comma separated)
      <input
        value={text}
        onChange={(event) => {
          setText(event.target.value)
          change(parse(event.target.value))
        }}
      />
    </label>
  )
}

export function Workbench({ draft, change, validate, gate, save, onBusy }: Props) {
  const [examples, setExamples] = useState<Example[]>([])
  const [mode, setMode] = useState<'visual' | 'json' | 'cisco'>('visual')
  const [selected, select] = useState(draft.devices[0]?.id ?? '')
  const [raw, setRaw] = useState(JSON.stringify(draft, null, 2))
  const [ios, setIos] = useState('')
  const [mapping, setMapping] = useState('{}')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [graph, setGraph] = useState<Analysis['graph']>()
  const [name, setName] = useState('Workbench revision')
  const device = draft.devices.find((d) => d.id === selected) ?? draft.devices[0]
  const endpoints = draft.devices.filter((d) => d.kind === 'endpoint')
  const used = new Set(draft.links.flatMap((l) => [l.a, l.b]))
  const free = draft.devices
    .flatMap((d) => d.interfaces.map((p) => d.id + ':' + p.name))
    .filter((p) => !used.has(p))
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  useEffect(() => {
    request<Example[]>('/examples')
      .then(setExamples)
      .catch((e) => setError(e instanceof Error ? e.message : 'Could not load examples.'))
  }, [])
  useEffect(() => {
    setRaw(JSON.stringify(draft, null, 2))
  }, [draft])
  const update = (action: (next: Topology) => void) => {
    const next = copy(draft)
    try {
      action(next)
      change(next)
      setError('')
      setMessage('')
    } catch (error) {
      setError(error instanceof Error ? error.message : String(error))
    }
  }
  const modifyDevice = (action: (next: Device) => void) =>
    update((next) => {
      const item = next.devices.find((d) => d.id === device?.id)
      if (item) action(item)
    })
  async function action(fn: () => Promise<void>) {
    if (busy) return
    setBusy(true)
    onBusy(true)
    setError('')
    setMessage('')
    try {
      await fn()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
      onBusy(false)
    }
  }
  async function normalize(topology: Topology) {
    const preview = await request<Preview>('/topology/simulate', { topology, failures: [] })
    return preview
  }
  function workingTopology() {
    return mode === 'json' ? (JSON.parse(raw) as Topology) : draft
  }
  function switchMode(next: typeof mode) {
    if (next === mode) return
    const selectMode = () => {
      setMode(next)
      if (next === 'cisco' && device?.kind === 'endpoint')
        select(draft.devices.find((d) => d.kind !== 'endpoint')?.id ?? '')
    }
    if (mode === 'json' && raw !== JSON.stringify(draft, null, 2)) {
      void action(async () => {
        const preview = await normalize(workingTopology())
        change(preview.topology)
        selectMode()
      })
    } else selectMode()
  }
  function addDevice(kind: Device['kind']) {
    const key = id(
      kind + '-',
      draft.devices.map((d) => d.id),
    )
    update((next) => {
      // Keep new endpoints and routers valid; edit the address before attaching.
      const placed = next.devices.every((d) => d.x != null && d.y != null)
      const x = placed ? Math.max(...next.devices.map((d) => d.x!)) + 1 : null
      next.devices.push({
        id: key,
        label: key,
        kind,
        up: true,
        interfaces: [
          {
            name: 'eth0',
            vlan: 1,
            ip: kind === 'switch' ? null : availableAddress(next),
            up: true,
          },
        ],
        routes: [],
        services: [],
        x,
        y: placed ? 0 : null,
        ospf: false,
      })
    })
    select(key)
  }
  function removeDevice() {
    if (!device || draft.devices.length <= 1) return
    update((next) => {
      next.devices = next.devices.filter((d) => d.id !== device.id)
      next.links = next.links.filter(
        (l) => !l.a.startsWith(device.id + ':') && !l.b.startsWith(device.id + ':'),
      )
      next.checks = next.checks.filter((c) => c.source !== device.id && c.destination !== device.id)
      next.rules = next.rules.filter((r) => r.at !== device.id)
      next.dependencies = (next.dependencies ?? []).filter(
        (d) => d.destination !== device.id && d.requires_destination !== device.id,
      )
    })
  }
  function addCheck() {
    if (endpoints.length < 2) return
    update((next) =>
      next.checks.push({
        id: id(
          'policy-',
          next.checks.map((c) => c.id),
        ),
        label: 'New requirement',
        source: endpoints[0].id,
        destination: endpoints[1].id,
        service: 'https',
        expect: 'permit',
      }),
    )
  }
  const modifyCheck = (index: number, patch: Partial<PolicyCheck>) =>
    update((next) => Object.assign(next.checks[index], patch))
  const modifyDependency = (index: number, patch: Partial<Dependency>) =>
    update((next) => Object.assign(next.dependencies![index], patch))
  const ruleDevices = draft.devices.filter((d) => d.kind !== 'switch')
  const modifyRule = (index: number, patch: Partial<Topology['rules'][number]>) =>
    update((next) => Object.assign(next.rules[index], patch))
  const moveRule = (index: number, offset: number) =>
    update((next) => {
      const newIndex = index + offset
      if (newIndex < 0 || newIndex >= next.rules.length) return
      const [rule] = next.rules.splice(index, 1)
      next.rules.splice(newIndex, 0, rule)
    })

  return (
    <section className="workbench">
      <div className="title">
        <div>
          <div className="eyebrow">
            <NetworkIcon size={15} /> Configuration workspace
          </div>
          <h1>Topology workbench</h1>
          <p>
            Build a synthetic network or modify an existing model. Validate the draft against the
            forwarding engine.
          </p>
        </div>
        <div className="actions">
          <button
            className="secondary"
            disabled={busy}
            onClick={() => void action(async () => download('routeproof-draft', workingTopology()))}
          >
            <Download size={16} /> Export JSON
          </button>
          <button
            className="primary"
            disabled={busy}
            onClick={() =>
              void action(async () => {
                const preview = await normalize(workingTopology())
                change(preview.topology)
                validate(preview)
              })
            }
          >
            <CircleCheck size={17} /> Validate draft
          </button>
          <button
            className="secondary"
            disabled={busy}
            onClick={() =>
              void action(async () => {
                const preview = await normalize(workingTopology())
                change(preview.topology)
                gate(preview.topology)
              })
            }
          >
            <GitCompareArrows size={16} /> Compare with gate
          </button>
        </div>
      </div>
      <div className="card workToolbar">
        <div className="segmented" aria-label="Editor mode">
          <button
            disabled={busy}
            aria-pressed={mode === 'visual'}
            onClick={() => switchMode('visual')}
          >
            <NetworkIcon size={16} /> Visual
          </button>
          <button disabled={busy} aria-pressed={mode === 'json'} onClick={() => switchMode('json')}>
            <Code2 size={16} /> JSON
          </button>
          <button
            disabled={busy}
            aria-pressed={mode === 'cisco'}
            onClick={() => switchMode('cisco')}
          >
            <Import size={16} /> Cisco import
          </button>
        </div>
        <label className="examplePicker">
          Load sample{' '}
          <select
            aria-label="Load sample"
            value=""
            disabled={busy}
            onChange={(e) => {
              const choice = e.target.value
              if (!choice) return
              void action(async () => {
                const topology = await request<Topology>('/examples/' + choice)
                const preview = await normalize(topology)
                change(preview.topology)
                select(preview.topology.devices[0]?.id ?? '')
                setMode('visual')
                setFrom('')
                setTo('')
              })
            }}
          >
            <option value="">Choose synthetic example…</option>
            {examples.map((e) => (
              <option key={e.id} value={e.id}>
                {e.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="successBox" role="status">
          {message}
        </p>
      )}
      {busy && (
        <p role="status" className="statusLine">
          Checking configuration…
        </p>
      )}
      <div inert={busy}>
        {mode === 'visual' && (
          <>
            <div className="workGrid">
              <div className="workCanvas">
                <Suspense fallback={<div className="card empty">Drawing draft…</div>}>
                  <Network
                    topology={draft}
                    inspect={(d) => select(d.id)}
                    graph={() =>
                      void action(async () => {
                        const result = await normalize(draft)
                        setGraph(result.report.after.graph)
                      })
                    }
                    onMove={(positions) =>
                      update((next) =>
                        next.devices.forEach((d) => Object.assign(d, positions[d.id])),
                      )
                    }
                  />
                </Suspense>
                <div className="card workAdd">
                  <span>Add device</span>
                  {(['router', 'switch', 'endpoint'] as const).map((kind) => (
                    <button key={kind} className="secondary" onClick={() => addDevice(kind)}>
                      <Plus size={15} />
                      {kind[0].toUpperCase() + kind.slice(1)}
                    </button>
                  ))}
                </div>
                <section className="card workFields">
                  <div className="panelHead">
                    <h2>
                      <Link2 size={17} /> Cable connections
                    </h2>
                  </div>
                  <div className="details">
                    <form
                      onSubmit={(event) => {
                        event.preventDefault()
                        if (from && to && from.split(':')[0] !== to.split(':')[0]) {
                          update((next) =>
                            next.links.push({
                              id: id(
                                'link-',
                                next.links.map((l) => l.id),
                              ),
                              a: from,
                              b: to,
                              up: true,
                              cost: 1,
                            }),
                          )
                          setFrom('')
                          setTo('')
                        }
                      }}
                    >
                      <div className="fieldGrid">
                        <label>
                          First free interface
                          <select value={from} required onChange={(e) => setFrom(e.target.value)}>
                            <option value="">Choose port</option>
                            {free.map((port) => (
                              <option key={port}>{port}</option>
                            ))}
                          </select>
                        </label>
                        <label>
                          Second free interface
                          <select value={to} required onChange={(e) => setTo(e.target.value)}>
                            <option value="">Choose port</option>
                            {free
                              .filter((port) => port.split(':')[0] !== from.split(':')[0])
                              .map((port) => (
                                <option key={port}>{port}</option>
                              ))}
                          </select>
                        </label>
                      </div>
                      <button
                        disabled={!from || !to || from.split(':')[0] === to.split(':')[0]}
                        className="secondary"
                      >
                        <Plus size={16} /> Add link
                      </button>
                    </form>
                    {draft.links.map((l, i) => (
                      <div key={l.id} className="workRow">
                        <div>
                          <strong>{l.id}</strong>
                          <p>
                            {l.a} ↔ {l.b}
                          </p>
                        </div>
                        <label className="compactField">
                          Cost{' '}
                          <input
                            type="number"
                            min={1}
                            max={65535}
                            value={l.cost}
                            onChange={(e) =>
                              update((next) => {
                                next.links[i].cost = Number(e.target.value)
                              })
                            }
                          />
                        </label>
                        <label className="checkbox">
                          <input
                            type="checkbox"
                            checked={l.up}
                            onChange={(e) =>
                              update((next) => {
                                next.links[i].up = e.target.checked
                              })
                            }
                          />{' '}
                          Up
                        </label>
                        <button
                          className="icon"
                          title={'Remove link ' + l.id}
                          aria-label={'Remove link ' + l.id}
                          onClick={() => update((next) => next.links.splice(i, 1))}
                        >
                          <Trash2 />
                        </button>
                      </div>
                    ))}
                  </div>
                </section>
              </div>
              <section className="card workInspector">
                <div className="panelHead">
                  <div>
                    <h2>Device inspector</h2>
                    <p className="muted">Select a device on the canvas</p>
                  </div>
                </div>
                {device && (
                  <div className="details workFields">
                    <label>
                      Selected device
                      <select value={device.id} onChange={(e) => select(e.target.value)}>
                        {draft.devices.map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.label} · {d.id}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Display name
                      <input
                        value={device.label}
                        onChange={(e) =>
                          modifyDevice((d) => {
                            d.label = e.target.value
                          })
                        }
                      />
                    </label>
                    <p>
                      <strong>
                        {device.kind} · {device.id}
                      </strong>
                    </p>
                    <div className="inline">
                      <label className="checkbox">
                        <input
                          type="checkbox"
                          checked={device.up}
                          onChange={(e) =>
                            modifyDevice((d) => {
                              d.up = e.target.checked
                            })
                          }
                        />{' '}
                        Device up
                      </label>
                      {device.kind === 'router' && (
                        <label className="checkbox">
                          <input
                            type="checkbox"
                            checked={device.ospf ?? false}
                            onChange={(e) =>
                              modifyDevice((d) => {
                                d.ospf = e.target.checked
                              })
                            }
                          />{' '}
                          OSPF
                        </label>
                      )}
                    </div>
                    {device.kind === 'endpoint' && (
                      <ServicesField
                        key={device.id}
                        services={device.services}
                        change={(services) =>
                          modifyDevice((d) => {
                            d.services = services
                          })
                        }
                      />
                    )}
                    <h3>Interfaces</h3>
                    {device.interfaces.map((port, i) => (
                      <div className="fieldBlock" key={port.name}>
                        <strong>{port.name}</strong>
                        <div className="fieldGrid">
                          {device.kind !== 'switch' && (
                            <label>
                              IP / CIDR
                              <input
                                value={port.ip ?? ''}
                                onChange={(e) =>
                                  modifyDevice((d) => {
                                    d.interfaces[i].ip = e.target.value
                                  })
                                }
                              />
                            </label>
                          )}
                          <label>
                            VLAN
                            <input
                              type="number"
                              min={1}
                              max={4094}
                              value={port.vlan}
                              onChange={(e) =>
                                modifyDevice((d) => {
                                  d.interfaces[i].vlan = Number(e.target.value)
                                })
                              }
                            />
                          </label>
                        </div>
                        <div className="split">
                          <label className="checkbox">
                            <input
                              type="checkbox"
                              checked={port.up}
                              onChange={(e) =>
                                modifyDevice((d) => {
                                  d.interfaces[i].up = e.target.checked
                                })
                              }
                            />{' '}
                            Interface up
                          </label>
                          {device.interfaces.length > 1 && (
                            <button
                              className="icon"
                              title="Remove interface"
                              aria-label={'Remove interface ' + port.name}
                              onClick={() =>
                                update((next) => {
                                  const d = next.devices.find((d) => d.id === device.id)!
                                  d.interfaces.splice(i, 1)
                                  d.routes = d.routes.filter((r) => r.port !== port.name)
                                  next.links = next.links.filter(
                                    (l) =>
                                      l.a !== d.id + ':' + port.name &&
                                      l.b !== d.id + ':' + port.name,
                                  )
                                  next.rules = next.rules.filter(
                                    (r) => r.at !== d.id || r.port !== port.name,
                                  )
                                })
                              }
                            >
                              <Trash2 />
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                    {device.kind !== 'endpoint' && (
                      <button
                        className="secondary"
                        onClick={() =>
                          modifyDevice((d) =>
                            d.interfaces.push({
                              name: id(
                                'port-',
                                d.interfaces.map((p) => p.name),
                              ),
                              ip: d.kind === 'switch' ? null : availableAddress(draft),
                              vlan: 1,
                              up: true,
                            }),
                          )
                        }
                      >
                        <Plus size={15} /> Add interface
                      </button>
                    )}
                    {device.kind !== 'switch' && (
                      <>
                        <h3>Static routes</h3>
                        {device.routes.map((route, i) => (
                          <div className="fieldBlock" key={i}>
                            <label>
                              Destination prefix
                              <input
                                value={route.prefix}
                                onChange={(e) =>
                                  modifyDevice((d) => {
                                    d.routes[i].prefix = e.target.value
                                  })
                                }
                              />
                            </label>
                            <label>
                              Next hop
                              <input
                                value={route.via}
                                onChange={(e) =>
                                  modifyDevice((d) => {
                                    d.routes[i].via = e.target.value
                                  })
                                }
                              />
                            </label>
                            <div className="fieldGrid">
                              <label>
                                Interface
                                <select
                                  value={route.port}
                                  onChange={(e) =>
                                    modifyDevice((d) => {
                                      d.routes[i].port = e.target.value
                                    })
                                  }
                                >
                                  {device.interfaces.map((p) => (
                                    <option key={p.name}>{p.name}</option>
                                  ))}
                                </select>
                              </label>
                              <label>
                                Metric
                                <input
                                  type="number"
                                  min={1}
                                  value={route.metric}
                                  onChange={(e) =>
                                    modifyDevice((d) => {
                                      d.routes[i].metric = Number(e.target.value)
                                    })
                                  }
                                />
                              </label>
                            </div>
                            <button
                              className="textButton"
                              onClick={() => modifyDevice((d) => d.routes.splice(i, 1))}
                            >
                              <Trash2 size={15} /> Remove route
                            </button>
                          </div>
                        ))}
                        {!device.routes.length && <p className="muted">No static routes</p>}
                        <button
                          className="secondary"
                          onClick={() =>
                            modifyDevice((d) =>
                              d.routes.push({
                                prefix: d.interfaces[0].ip?.includes(':') ? '::/0' : '0.0.0.0/0',
                                via: d.interfaces[0].ip?.includes(':')
                                  ? '2001:db8::1'
                                  : '192.0.2.1',
                                metric: 1,
                                port: d.interfaces[0].name,
                              }),
                            )
                          }
                        >
                          <Plus size={15} /> Add route
                        </button>
                      </>
                    )}
                    <button
                      className="secondary dangerButton"
                      disabled={draft.devices.length <= 1}
                      onClick={removeDevice}
                    >
                      <Trash2 size={16} /> Remove device and references
                    </button>
                  </div>
                )}
              </section>
            </div>
            <section className="card workFields changePolicies">
              <div className="panelHead">
                <h2>Policy requirements</h2>
                <button className="secondary" disabled={endpoints.length < 2} onClick={addCheck}>
                  <Plus size={16} /> Add check
                </button>
              </div>
              <div className="details policyGrid">
                {draft.checks.map((check, i) => (
                  <div className="fieldBlock" key={check.id}>
                    <div className="split">
                      <strong>{check.id}</strong>
                      <button
                        className="icon"
                        aria-label={'Remove check ' + check.id}
                        onClick={() => update((next) => next.checks.splice(i, 1))}
                      >
                        <Trash2 />
                      </button>
                    </div>
                    <label>
                      Requirement name
                      <input
                        value={check.label}
                        onChange={(e) => modifyCheck(i, { label: e.target.value })}
                      />
                    </label>
                    <div className="fieldGrid">
                      <label>
                        Source
                        <select
                          value={check.source}
                          onChange={(e) => modifyCheck(i, { source: e.target.value })}
                        >
                          {endpoints.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Destination
                        <select
                          value={check.destination}
                          onChange={(e) => modifyCheck(i, { destination: e.target.value })}
                        >
                          {endpoints.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.label}
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>
                    <div className="fieldGrid">
                      <label>
                        Service
                        <input
                          value={check.service}
                          onChange={(e) => modifyCheck(i, { service: e.target.value })}
                        />
                      </label>
                      <label>
                        Expected policy
                        <select
                          value={check.expect}
                          onChange={(e) =>
                            modifyCheck(i, { expect: e.target.value as PolicyCheck['expect'] })
                          }
                        >
                          <option>permit</option>
                          <option>deny</option>
                        </select>
                      </label>
                    </div>
                  </div>
                ))}
                {!draft.checks.length && (
                  <p className="empty">
                    Add two endpoints and a policy check to validate communication.
                  </p>
                )}
              </div>
            </section>
            <section className="card workFields changePolicies">
              <div className="panelHead">
                <div>
                  <h2>Access control rules</h2>
                  <p className="muted">
                    Ordered first-match rules with separate ingress and egress scopes.
                  </p>
                </div>
                <button
                  className="secondary"
                  disabled={!ruleDevices.length}
                  onClick={() =>
                    update((next) => {
                      const node = ruleDevices.find((d) => d.kind === 'router') ?? ruleDevices[0]
                      const any = node.interfaces[0]?.ip?.includes(':') ? '::/0' : '0.0.0.0/0'
                      next.rules.push({
                        at: node.id,
                        source: any,
                        destination: any,
                        service: null,
                        action: 'deny',
                        port: null,
                        direction: null,
                      })
                    })
                  }
                >
                  <Plus size={16} /> Add rule
                </button>
              </div>
              <div className="details policyGrid">
                {draft.rules.map((rule, i) => (
                  <div className="fieldBlock" key={i}>
                    <div className="split">
                      <strong>Rule {i + 1}</strong>
                      <div className="inline">
                        <button
                          className="icon"
                          disabled={i === 0}
                          aria-label={`Move rule ${i + 1} up`}
                          onClick={() => moveRule(i, -1)}
                        >
                          <ArrowUp />
                        </button>
                        <button
                          className="icon"
                          disabled={i === draft.rules.length - 1}
                          aria-label={`Move rule ${i + 1} down`}
                          onClick={() => moveRule(i, 1)}
                        >
                          <ArrowDown />
                        </button>
                        <button
                          className="icon"
                          aria-label={`Remove rule ${i + 1}`}
                          onClick={() => update((next) => next.rules.splice(i, 1))}
                        >
                          <Trash2 />
                        </button>
                      </div>
                    </div>
                    <div className="fieldGrid">
                      <label>
                        Rule device
                        <select
                          value={rule.at}
                          onChange={(e) =>
                            modifyRule(i, { at: e.target.value, port: null, direction: null })
                          }
                        >
                          {ruleDevices.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Rule action
                        <select
                          value={rule.action}
                          onChange={(e) => modifyRule(i, { action: e.target.value })}
                        >
                          <option>permit</option>
                          <option>deny</option>
                        </select>
                      </label>
                    </div>
                    <div className="fieldGrid">
                      <label>
                        Source CIDR
                        <input
                          value={rule.source}
                          onChange={(e) => modifyRule(i, { source: e.target.value })}
                        />
                      </label>
                      <label>
                        Destination CIDR
                        <input
                          value={rule.destination}
                          onChange={(e) => modifyRule(i, { destination: e.target.value })}
                        />
                      </label>
                    </div>
                    <label>
                      Service (empty means all)
                      <input
                        value={rule.service ?? ''}
                        onChange={(e) => modifyRule(i, { service: e.target.value || null })}
                      />
                    </label>
                    <div className="fieldGrid">
                      <label>
                        Rule interface
                        <select
                          value={rule.port ?? ''}
                          onChange={(e) =>
                            modifyRule(i, {
                              port: e.target.value || null,
                              direction: e.target.value ? (rule.direction ?? 'in') : null,
                            })
                          }
                        >
                          <option value="">Global</option>
                          {draft.devices
                            .find((d) => d.id === rule.at)
                            ?.interfaces.map((p) => (
                              <option key={p.name}>{p.name}</option>
                            ))}
                        </select>
                      </label>
                      <label>
                        Direction
                        <select
                          disabled={!rule.port}
                          value={rule.direction ?? 'in'}
                          onChange={(e) =>
                            modifyRule(i, { direction: e.target.value as 'in' | 'out' })
                          }
                        >
                          <option value="in">Ingress</option>
                          <option value="out">Egress</option>
                        </select>
                      </label>
                    </div>
                  </div>
                ))}
                {!draft.rules.length && (
                  <p className="empty">
                    No explicit rules. The native model permits unmatched traffic.
                  </p>
                )}
              </div>
            </section>
            <section className="card workFields changePolicies">
              <div className="panelHead">
                <h2>Service dependencies</h2>
                <button
                  className="secondary"
                  disabled={endpoints.length < 2}
                  onClick={() =>
                    update((next) => {
                      next.dependencies ??= []
                      next.dependencies.push({
                        destination: endpoints[0].id,
                        service: 'https',
                        requires_destination: endpoints[1].id,
                        requires_service: 'dns',
                      })
                    })
                  }
                >
                  <Plus size={16} /> Add dependency
                </button>
              </div>
              <div className="details policyGrid">
                {(draft.dependencies ?? []).map((dependency, i) => (
                  <div className="fieldBlock" key={i}>
                    <div className="split">
                      <strong>Dependency {i + 1}</strong>
                      <button
                        className="icon"
                        aria-label={'Remove dependency ' + (i + 1)}
                        onClick={() => update((next) => next.dependencies!.splice(i, 1))}
                      >
                        <Trash2 />
                      </button>
                    </div>
                    <div className="fieldGrid">
                      <label>
                        Application host
                        <select
                          value={dependency.destination}
                          onChange={(e) => modifyDependency(i, { destination: e.target.value })}
                        >
                          {endpoints.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Application service
                        <input
                          value={dependency.service}
                          onChange={(e) => modifyDependency(i, { service: e.target.value })}
                        />
                      </label>
                    </div>
                    <div className="fieldGrid">
                      <label>
                        Required host
                        <select
                          value={dependency.requires_destination}
                          onChange={(e) =>
                            modifyDependency(i, { requires_destination: e.target.value })
                          }
                        >
                          {endpoints.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Required service
                        <input
                          value={dependency.requires_service}
                          onChange={(e) =>
                            modifyDependency(i, { requires_service: e.target.value })
                          }
                        />
                      </label>
                    </div>
                  </div>
                ))}
                {!(draft.dependencies ?? []).length && (
                  <p className="empty">
                    Define an application dependency for coupled service validation.
                  </p>
                )}
              </div>
            </section>
          </>
        )}
        {mode === 'json' && (
          <section className="card workJson">
            <div className="panelHead">
              <h2>Topology JSON</h2>
              <label className="file">
                <Upload size={15} /> Import JSON
                <input
                  aria-label="Load draft JSON"
                  type="file"
                  accept=".json,application/json"
                  onChange={async (e) => {
                    const file = e.target.files?.[0]
                    if (!file) return
                    if (file.size > 2 * 1024 * 1024) {
                      setError('Choose a JSON file smaller than 2 MiB.')
                      return
                    }
                    setRaw(await file.text())
                  }}
                />
              </label>
            </div>
            <div className="details">
              <textarea
                className="largeEditor"
                aria-label="Draft topology JSON"
                spellCheck={false}
                value={raw}
                onChange={(e) => setRaw(e.target.value)}
              />
              <button
                className="primary"
                disabled={busy}
                onClick={() =>
                  void action(async () => {
                    const preview = await normalize(workingTopology())
                    change(preview.topology)
                    setMode('visual')
                  })
                }
              >
                Apply validated JSON
              </button>
            </div>
          </section>
        )}
        {mode === 'cisco' && (
          <section className="card workJson">
            <div className="panelHead">
              <h2>Import Cisco-style configuration</h2>
            </div>
            <form
              className="details"
              onSubmit={(e) => {
                e.preventDefault()
                void action(async () => {
                  const payload = await request<Preview>('/topology/import-cisco', {
                    topology: draft,
                    device: device?.id,
                    config: ios,
                    port_map: JSON.parse(mapping),
                  })
                  change(payload.topology)
                  setMode('visual')
                  setMessage('Configuration imported into the draft. Validate before saving.')
                })
              }}
            >
              <p>
                Apply a supported lab-device configuration to an existing model. Physical cable
                attachments stay in the topology. Unsupported commands are reported by the importer.
              </p>
              {draft.devices.some((d) => d.id === 'core') && (
                <button
                  type="button"
                  className="secondary"
                  onClick={() => {
                    select('core')
                    setIos(coreConfig)
                    setMapping(
                      JSON.stringify(
                        {
                          'GigabitEthernet0/0': 'lan30',
                          'GigabitEthernet0/1': 'primary',
                          'GigabitEthernet0/2': 'standby',
                        },
                        null,
                        2,
                      ),
                    )
                  }}
                >
                  Load campus Core example
                </button>
              )}
              <label>
                Device
                <select value={device?.id ?? ''} onChange={(e) => select(e.target.value)}>
                  {draft.devices
                    .filter((d) => d.kind !== 'endpoint')
                    .map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.label} · {d.id}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                Configuration text
                <textarea
                  className="largeEditor iosEditor"
                  required
                  value={ios}
                  onChange={(e) => setIos(e.target.value)}
                  placeholder={
                    'interface primary\n ip address 10.42.90.2 255.255.255.252\n no shutdown\n!\nip route 10.42.10.0 255.255.255.0 primary 10.42.90.1 5'
                  }
                  spellCheck={false}
                />
              </label>
              <label>
                Optional interface mapping (JSON)
                <textarea
                  className="mappingEditor"
                  value={mapping}
                  onChange={(e) => setMapping(e.target.value)}
                  spellCheck={false}
                />
              </label>
              <button className="primary" disabled={busy}>
                Import configuration
              </button>
            </form>
          </section>
        )}
        {save && (
          <form
            className="card workSave"
            onSubmit={(e) => {
              e.preventDefault()
              void action(async () => {
                const preview = await normalize(workingTopology())
                save(name, preview.topology)
              })
            }}
          >
            <label>
              Snapshot name
              <input
                required
                value={name}
                maxLength={100}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
            <button className="primary" disabled={busy}>
              <Save size={16} /> Save revision
            </button>
          </form>
        )}
      </div>
      {graph && (
        <Modal title="Draft graph analysis" close={() => setGraph(undefined)}>
          <GraphDetails graph={graph} topology={draft} />
        </Modal>
      )}
    </section>
  )
}
