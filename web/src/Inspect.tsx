import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  ArrowLeft,
  ChevronRight,
  CircleCheck,
  CircleX,
  Download,
  FileCode2,
  Printer,
  ShieldCheck,
  X,
} from 'lucide-react'
import { download } from './api'
import {
  availablePorts,
  type Analysis,
  type Failure,
  type RehearsalReport,
  type Device,
  type Result,
  type Scenario,
  type Topology,
  failures,
} from './model'

export function Modal({
  title,
  close,
  children,
  large = false,
}: {
  title: string
  close: () => void
  children: ReactNode
  large?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      aria-labelledby="modal-title"
      ref={ref}
      className={large ? 'large' : ''}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
    >
      <div className="panelHead">
        <h2 id="modal-title">{title}</h2>
        <button aria-label="Close" className="icon" onClick={close}>
          <X />
        </button>
      </div>
      <div className="dialogBody">{children}</div>
    </dialog>
  )
}

export function DeviceDetails({
  device,
  topology,
  activeRoutes,
}: {
  device: Device
  topology: Topology
  activeRoutes?: NonNullable<Analysis['routing_tables']>[string]
}) {
  const links = topology.links.filter((l) =>
    [l.a, l.b].some((p) => p.startsWith(device.id + ':')),
  )
  const rules = topology.rules.filter((r) => r.at === device.id)
  const ports = availablePorts(topology)
  return (
    <div className="details">
      <p>
        <span className={'pill ' + (device.up ? 'success' : 'bad')}>
          {device.up ? 'Up' : 'Down'}
        </span>{' '}
        {device.kind} · {device.id}
      </p>
      {device.kind === 'endpoint' && (
        <p>Hosted services · {device.services.join(', ') || 'None'}</p>
      )}
      {device.kind === 'router' && <p>Routing · Static IPv4/IPv6{device.ospf ? ' + modeled OSPF enabled' : ''}</p>}
      {(topology.dependencies ?? []).filter((d) => d.destination === device.id).map((d, i) => <p key={i}><strong>{d.service}</strong> requires {d.requires_service} on {d.requires_destination}</p>)}
      <h3>Interfaces</h3>
      {device.interfaces.map((p) => (
        <div key={p.name}>
          <strong>{p.name}</strong> · {p.up ? 'Up' : 'Down'} · VLAN {p.vlan}{' '}
          {p.ip && <code>{p.ip}</code>}
        </div>
      ))}
      {device.kind !== 'switch' && (
        <>
          <h3>Static routes</h3>
          {device.routes.length ? (
            device.routes.map((r, i) => (
              <div key={i}>
                <code>{r.prefix}</code> via <code>{r.via}</code> · {r.port} ·
                metric {r.metric}
              </div>
            ))
          ) : (
            <p>No static routes configured.</p>
          )}
        </>
      )}
      {!!activeRoutes?.length && <><h3>Active forwarding entries</h3>{activeRoutes.map((route, i) => <div key={i}><code>{route.prefix}</code> · {route.protocol.toUpperCase()} · {route.via ? 'via ' + route.via : 'direct'} · {route.port} · metric {route.metric}</div>)}</>}
      <h3>Attached links</h3>
      {links.length ? (
        links.map((l) => (
          <div key={l.id}>
            <strong>{l.id}</strong> ·{' '}
            {l.up && ports.has(l.a) && ports.has(l.b) ? 'Up' : 'Down'} · cost{' '}
            {l.cost}
            <br />
            <code>
              {l.a} ↔ {l.b}
            </code>
          </div>
        ))
      ) : (
        <p>No links attached.</p>
      )}
      {rules.length > 0 && (
        <>
          <h3>Access rules in order</h3>
          {rules.map((r, i) => (
            <div key={i}>
              {r.action} {r.service || 'all'} ·{' '}
              <code>
                {r.source} → {r.destination}
              </code>
              {r.port && ' · ' + r.port + ' ' + (r.direction ?? '')}
            </div>
          ))}
        </>
      )}
    </div>
  )
}

export function GraphDetails({
  graph,
  topology,
}: {
  graph: Analysis['graph']
  topology: Topology
}) {
  const names = new Map(topology.devices.map((d) => [d.id, d.label]))
  const display = (ids: string[], sep = ', ') =>
    ids.map((i) => names.get(i) || i).join(sep) || 'None'
  return (
    <div className="details">
      <p>
        These paths use active physical links. Forwarding also depends on VLANs,
        route selection, return traffic and access rules.
      </p>
      <h3>Connected components · {graph.components.length}</h3>
      {graph.components.length ? (
        graph.components.map((ids, i) => (
          <div key={i}>
            <strong>Group {i + 1}</strong> · {display(ids)}
          </div>
        ))
      ) : (
        <p>No active devices.</p>
      )}
      <h3>Articulation points · {graph.articulations.length}</h3>
      <p>{display(graph.articulations)}</p>
      <h3>Bridges · {graph.bridges.length}</h3>
      <p>
        {graph.bridges.map((pair) => display(pair, ' ↔ ')).join(', ') || 'None'}
      </p>
      <h3>Breadth-first traversal</h3>
      <p>{display(graph.bfs, ' → ')}</p>
      <h3>Depth-first traversal</h3>
      <p>{display(graph.dfs, ' → ')}</p>
      <h3>
        Minimum physical cost{' '}
        {graph.bfs.length > 0 && 'from ' + display([graph.bfs[0]])}
      </h3>
      <p>
        {Object.entries(graph.distances)
          .map(([id, cost]) => display([id]) + ' (' + cost + ')')
          .join(', ') || 'None'}
      </p>
    </div>
  )
}

function Status({ passed }: { passed: boolean }) {
  return passed ? (
    <CircleCheck aria-label="Pass" className="ok" />
  ) : (
    <CircleX aria-label="Fail" className="fail" />
  )
}

type ChecksProps = {
  checks: Result[]
  current?: Result
  detail: boolean
  select: (r: Result) => void
  back: () => void
}
export function Checks({ checks, current, detail, select, back }: ChecksProps) {
  const passed = checks.filter((c) => c.passed).length
  // Put failed intents first without reordering the saved topology.
  const sorted = [...checks].sort((a, b) => Number(a.passed) - Number(b.passed))
  return (
    <section className="card checks" aria-label="Policy checks">
      <div className="panelHead">
        {detail ? (
          <button onClick={back} className="textButton">
            <ArrowLeft size={16} />
            All checks
          </button>
        ) : (
          <h2>
            <ShieldCheck size={20} /> Policy checks
          </h2>
        )}
        <span
          className={
            'pill ' +
            (!checks.length ? '' : passed === checks.length ? 'success' : 'bad')
          }
        >
          {passed}/{checks.length} passed
        </span>
      </div>
      <div className="rows">
        {detail && current ? (
          <div className="details checkDetail">
            <h3>
              <Status passed={current.passed} />
              {current.label}
            </h3>
            <p>
              <strong>
                {current.expect === 'deny' ? 'Deny' : 'Permit'}{' '}
                {current.service.toUpperCase()}
              </strong>{' '}
              · {current.source} → {current.destination}
            </p>
            <p>{current.reason}</p>
            {current.fix && (
              <div className="advice">
                <strong>Suggested correction</strong>
                <br />
                {current.fix}
              </div>
            )}
            <h3>Forward path</h3>
            <p>{current.forward.join(' → ') || 'No forward hops'}</p>
            <h3>Return path</h3>
            <p>{current.reverse.join(' → ') || 'No return hops'}</p>
            {current.steps.length > 0 && (
              <>
                <h3>Decision trace</h3>
                <ol>
                  {current.steps.map((step, i) => (
                    <li key={i}>{step}</li>
                  ))}
                </ol>
              </>
            )}
          </div>
        ) : (
          sorted.map((c) => (
            <button
              key={c.id}
              className={'check' + (current?.id === c.id ? ' selected' : '')}
              onClick={() => select(c)}
            >
              <Status passed={c.passed} />
              <span>
                <strong>{c.label.replace(' · ', ' → ')}</strong>
                <small>
                  {c.service.toUpperCase()} <span>·</span>{' '}
                  {c.expect === 'permit' ? 'Must allow' : 'Must deny'}
                </small>
              </span>
              <ChevronRight size={16} />
            </button>
          ))
        )}
        {!checks.length && (
          <p className="empty">
            No checks defined. Add permitted or prohibited flows in a new
            version.
          </p>
        )}
      </div>
    </section>
  )
}

export function Rehearsal({
  report,
  snapshotId,
  checks,
  simulate,
}: {
  report: RehearsalReport
  snapshotId: number
  checks: Result[]
  simulate: (failure: Failure) => void
}) {
  const [kind, setKind] = useState('')
  const names = new Map(checks.map((check) => [check.id, check.label]))
  const filtered = report.scenarios.filter(
    ({ failure }) => !kind || failure.kind === kind,
  )
  return (
    <div className="details">
      <div className="split">
        <strong>
          Snapshot #{snapshotId} · {report.scenarios.length} scenarios
        </strong>
        <button
          className="secondary"
          onClick={() =>
            download('rehearsal-' + snapshotId, {
              snapshot_id: snapshotId,
              ...report,
            })
          }
        >
          <Download size={16} /> Export JSON
        </button>
      </div>
      <p>
        {report.passed}/{report.checks} checks pass in the baseline. Each fault
        runs independently. Open a scenario to save its full trace and report.
      </p>
      <label className="rehearsalFilter">
        Fault type
        <select value={kind} onChange={(event) => setKind(event.target.value)}>
          <option value="">All fault types</option>
          {Object.entries(failures).map(([value, label]) => (
            <option value={value} key={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      {!filtered.length && (
        <p className="empty">No eligible faults match this filter.</p>
      )}
      {filtered.map(({ failure, components, regressions, rerouted }) => (
        <div
          className="history rehearsalRow"
          key={failure.kind + ':' + failure.target}
        >
          <div>
            <strong>
              {failures[failure.kind]} · {failure.target}
            </strong>
            <p>
              {regressions.length} regressions · {rerouted.length} rerouted ·{' '}
              {components} physical {components === 1 ? 'group' : 'groups'}
            </p>
            {!!regressions.length && (
              <p>{regressions.map((id) => names.get(id) ?? id).join(', ')}</p>
            )}
          </div>
          <button
            className="secondary"
            aria-label={
              'Simulate ' + failures[failure.kind] + ' ' + failure.target
            }
            onClick={() => simulate(failure)}
          >
            Simulate
          </button>
        </div>
      ))}
    </div>
  )
}

export function Changes({ scenario }: { scenario: Scenario }) {
  const {
    before,
    after,
    diff,
    regressions,
    recoveries,
    rerouted,
    added,
    removed,
  } = scenario.report
  const labels = (ids: string[], analysis = after) =>
    ids
      .map((id) => analysis.checks.find((c) => c.id === id)?.label ?? id)
      .join(', ') || 'None'
  const pass = (a: Analysis) =>
    a.checks.filter((c) => c.passed).length + '/' + a.checks.length
  return (
    <section className="card changes">
      <div className="panelHead">
        <h2>Impact report</h2>
        <div className="actions noPrint"><button className="secondary" onClick={() => window.print()}><Printer size={16}/> Print / PDF</button><button className="secondary" onClick={() => download('impact-report', scenario)}><Download size={16}/> JSON report</button></div>
      </div>
      <div className="details">
        <p>
          {scenario.title} · {pass(before)} → {pass(after)} checks passed
        </p>
        <p className="muted">
          Engine {scenario.report.engine_version ?? 'version unavailable'}
        </p>
        <p>
          <strong>Regressions</strong> · {labels(regressions)}
        </p>
        <p>
          <strong>Recoveries</strong> · {labels(recoveries)}
        </p>
        <p>
          <strong>Rerouted</strong> · {labels(rerouted)}
        </p>
        {!!added.length && (
          <p>
            <strong>Added checks</strong> · {labels(added)}
          </p>
        )}
        {!!removed.length && (
          <p>
            <strong>Removed checks</strong> · {labels(removed, before)}
          </p>
        )}
        {after.checks
          .filter((c) => !c.passed)
          .map((c) => (
            <div key={c.id} className="advice">
              <strong>{c.label}</strong> · {c.reason}
              <br />
              {c.fix}
            </div>
          ))}
        <details>
          <summary>
            <FileCode2 size={16} /> Configuration diff
          </summary>
          {diff.length ? (
            <div className="diffColumns">
              <div><h3>Before</h3><pre>{diff.filter((line) => !line.startsWith('+')).map((line, i) => <span key={i} className={line.startsWith('-') ? 'diffRemoved' : ''}>{line.trimEnd()}{'\n'}</span>)}</pre></div>
              <div><h3>After</h3><pre>{diff.filter((line) => !line.startsWith('-')).map((line, i) => <span key={i} className={line.startsWith('+') ? 'diffAdded' : ''}>{line.trimEnd()}{'\n'}</span>)}</pre></div>
            </div>
          ) : (
            <p>Both configurations are identical.</p>
          )}
        </details>
      </div>
    </section>
  )
}
