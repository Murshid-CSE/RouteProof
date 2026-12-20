import { useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronRight,
  CircuitBoard,
  Download,
  GitCompareArrows,
  LoaderCircle,
  Printer,
  ShieldAlert,
  ShieldCheck,
  Wand2,
} from 'lucide-react'
import { request, download } from './api'
import {
  scenarioName,
  type GateReport,
  type GateScenario,
  type Snapshot,
  type Topology,
  type Version,
} from './model'

type Draft = { label: string; topology: Topology }
type Example = { id: string; label: string }

export function Gate({
  current,
  versions,
  draft,
  guided,
  inspect,
  edit,
}: {
  current: Snapshot
  versions: Version[]
  draft?: Draft
  guided?: boolean
  inspect: (before: Topology, after: Topology, scenario: GateScenario) => void
  edit: (topology: Topology) => void
}) {
  const [examples, setExamples] = useState<Example[]>([])
  const baseline = versions.find((v) => v.parent_id === null) ?? current
  const backup = versions.find((v) => v.name === 'Backup route removed')
  const [base, setBase] = useState(guided ? 'example:campus' : 'snapshot:' + baseline.id)
  const [proposal, setProposal] = useState(
    draft ? 'draft' : !guided && backup ? 'snapshot:' + backup.id : 'example:backup-route-removed',
  )
  const [maxFaults, setMaxFaults] = useState<1 | 2>(1)
  const [report, setReport] = useState<GateReport>()
  const [inputs, setInputs] = useState<{ before: Topology; after: Topology }>()
  const [labels, setLabels] = useState({ before: '', after: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState<'regressions' | 'all' | 'dual'>('all')
  const [selection, setSelection] = useState(0)
  const [corrected, setCorrected] = useState(false)
  const [custom, setCustom] = useState<Draft>()
  const generation = useRef(0)
  useEffect(() => {
    request<Example[]>('/examples')
      .then(setExamples)
      .catch((e) => setError(e instanceof Error ? e.message : 'Could not load examples.'))
    return () => {
      generation.current += 1
    }
  }, [])
  useEffect(() => {
    if (draft) {
      generation.current += 1
      setBusy(false)
      setProposal('draft')
      setReport(undefined)
      setCorrected(false)
    }
  }, [draft])

  const choices = [
    ...versions.map((v) => ({ id: 'snapshot:' + v.id, label: '#' + v.id + ' · ' + v.name })),
    ...examples.map((e) => ({ id: 'example:' + e.id, label: 'Example · ' + e.label })),
    ...(draft ? [{ id: 'draft', label: 'Draft · ' + draft.label }] : []),
    ...(custom ? [{ id: 'corrected', label: custom.label }] : []),
  ]
  const label = (id: string) => choices.find((option) => option.id === id)?.label ?? id

  async function getTopology(id: string) {
    if (id === 'draft' && draft) return draft.topology
    if (id === 'corrected' && custom) return custom.topology
    if (id.startsWith('example:')) return request<Topology>('/examples/' + id.slice(8))
    return (await request<Snapshot>('/snapshots/' + id.slice(9))).topology
  }

  async function run(correction?: Topology, correctionLabel?: string) {
    const requestId = ++generation.current
    setBusy(true)
    setError('')
    try {
      const before = correction && inputs ? inputs.before : await getTopology(base)
      const after = correction ?? (await getTopology(proposal))
      const nextReport = await request<GateReport>('/change-gate', {
        before,
        after,
        max_faults: maxFaults,
      })
      if (requestId !== generation.current) return
      setInputs({ before, after })
      setLabels({ before: label(base), after: correctionLabel ?? label(proposal) })
      setReport(nextReport)
      const primaryEvidence = nextReport.scenarios.findIndex(
        (s) =>
          s.faults.length === 1 &&
          s.faults[0].kind === 'link' &&
          s.faults[0].target === 'Primary' &&
          s.regressions.length > 0,
      )
      setSelection(
        primaryEvidence >= 0
          ? primaryEvidence
          : Math.max(
              0,
              nextReport.scenarios.findIndex((s) => s.blocking.length > 0),
            ),
      )
      setFilter(nextReport.scenarios.some((row) => row.blocking.length) ? 'regressions' : 'all')
      if (correction) {
        setCorrected(true)
        setCustom({ label: correctionLabel ?? 'Corrected proposal', topology: correction })
        setProposal('corrected')
      } else {
        setCorrected(false)
      }
    } catch (e) {
      if (requestId === generation.current)
        setError(e instanceof Error ? e.message : 'Could not validate this change.')
    } finally {
      if (requestId === generation.current) setBusy(false)
    }
  }

  const rows = report?.scenarios ?? []
  const problemRows = rows.filter((s) => s.blocking.length)
  const baselineRow = rows.find((s) => !s.faults.length)
  const worst = rows.reduce<GateScenario | undefined>(
    (a, b) => (!a || b.blocking.length > a.blocking.length ? b : a),
    undefined,
  )
  const visible = rows
    .map((row, index) => ({ row, index }))
    .filter(
      ({ row }) =>
        filter === 'all' ||
        (filter === 'regressions' ? row.blocking.length : row.faults.length === 2),
    )
  const visibleSelection = visible.find(({ index }) => index === selection) ?? visible[0]
  const selected = visibleSelection?.row
  const removedSafeguards =
    selected?.blocking.filter(
      (id) =>
        !selected.regressions.includes(id) && !selected.issues.some((issue) => issue.id === id),
    ) ?? []
  const DecisionIcon =
    report?.decision === 'BLOCK'
      ? ShieldAlert
      : report?.decision === 'WARNING'
        ? AlertTriangle
        : ShieldCheck

  return (
    <section className="gatePage">
      <div className="title">
        <div>
          <div className="eyebrow">
            <GitCompareArrows size={15} /> Change assurance
          </div>
          <h1>Network change gate</h1>
          <p>Compare the same failure conditions before approving a proposed configuration.</p>
        </div>
        {report && (
          <div className="actions noPrint">
            <button
              className="secondary"
              onClick={() => download('routeproof-change-gate', { inputs, labels, ...report })}
            >
              <Download size={16} /> Export JSON
            </button>
            <button className="secondary" onClick={() => window.print()}>
              <Printer size={16} /> Print / PDF
            </button>
          </div>
        )}
      </div>
      <form
        className="card gateControls noPrint"
        onSubmit={(event) => {
          event.preventDefault()
          void run()
        }}
        aria-label="Gate configuration"
      >
        <label>
          Baseline configuration
          <select
            disabled={busy}
            value={base}
            onChange={(e) => {
              setBase(e.target.value)
              setReport(undefined)
              setError('')
            }}
          >
            {choices.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        <ArrowRight className="controlArrow" size={20} />
        <label>
          Proposed configuration
          <select
            disabled={busy}
            value={proposal}
            onChange={(e) => {
              setProposal(e.target.value)
              setReport(undefined)
              setError('')
            }}
          >
            {choices.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Fault coverage
          <select
            disabled={busy}
            value={maxFaults}
            onChange={(e) => {
              setMaxFaults(Number(e.target.value) as 1 | 2)
              setReport(undefined)
              setError('')
            }}
          >
            <option value={1}>Single failures</option>
            <option value={2}>Selected dual failures</option>
          </select>
        </label>
        <button className="primary" disabled={busy || !choices.some((c) => c.id === proposal)}>
          {busy ? <LoaderCircle className="spin" size={17} /> : <ShieldCheck size={17} />}
          {busy ? 'Validating…' : 'Validate change'}
        </button>
      </form>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {busy && (
        <p className="statusLine" role="status">
          Computing forwarding, policy and resilience evidence for both configurations…
        </p>
      )}
      {report && baselineRow ? (
        <>
          <div className={'decisionBanner ' + report.decision.toLowerCase()}>
            <div className="decisionIcon">
              <DecisionIcon size={31} />
            </div>
            <div>
              <span className="eyebrow">Change decision</span>
              <h2>{report.decision}</h2>
              <p>
                {labels.before} <ArrowRight size={13} /> {labels.after}
              </p>
              <ul>
                {report.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
              {corrected && (
                <p className="corrected">
                  <CheckCircle2 size={16} /> Correction evaluated against the selected fault
                  coverage.
                </p>
              )}
            </div>
          </div>
          <div className="gateMetrics">
            <div className="card metric">
              <span>Normal operation</span>
              <strong>
                {baselineRow.before.passed}/{baselineRow.before.total} <ArrowRight size={18} />{' '}
                {baselineRow.after.passed}/{baselineRow.after.total}
              </strong>
              <small>Checks passed before and after</small>
            </div>
            <div className="card metric">
              <span>Scenarios evaluated</span>
              <strong>{rows.length}</strong>
              <small>Including normal operation</small>
            </div>
            <div className="card metric">
              <span>Blocking scenarios</span>
              <strong className={problemRows.length ? 'fail' : 'ok'}>{problemRows.length}</strong>
              <small>Policy violations requiring review</small>
            </div>
            <div className="card metric">
              <span>Most violations in a scenario</span>
              <strong>{worst?.blocking.length ?? 0}</strong>
              <small>{worst ? scenarioName(worst.faults) : 'No scenarios'}</small>
            </div>
          </div>
          <div className="gateGrid">
            <section className="card matrix">
              <div className="panelHead">
                <div>
                  <h2>Resilience matrix</h2>
                  <p className="muted">
                    {visible.length} of {rows.length} scenarios shown · matched fault conditions
                  </p>
                </div>
                <label className="filterLabel noPrint">
                  <span className="sr-only">Filter scenarios</span>
                  <select
                    value={filter}
                    onChange={(e) => setFilter(e.target.value as typeof filter)}
                  >
                    <option value="all">All scenarios</option>
                    <option value="regressions">Blocking only</option>
                    <option value="dual">Dual failures</option>
                  </select>
                </label>
              </div>
              <div className="matrixRows">
                <div className="matrixHeader">
                  <span>Fault scenario</span>
                  <span>Before</span>
                  <span>After</span>
                  <span>Blocking</span>
                  <span />
                </div>
                {visible.map(({ row, index }) => (
                  <button
                    key={index}
                    className={'matrixRow' + (visibleSelection?.index === index ? ' selected' : '')}
                    onClick={() => setSelection(index)}
                    aria-pressed={visibleSelection?.index === index}
                  >
                    <span>
                      <strong>{scenarioName(row.faults)}</strong>
                      <small>
                        {row.after.components} physical component
                        {row.after.components === 1 ? '' : 's'}
                      </small>
                    </span>
                    <span className="fraction">
                      {row.before.passed}/{row.before.total}
                    </span>
                    <span className="fraction">
                      {row.after.passed}/{row.after.total}
                    </span>
                    <span className={'countBadge' + (row.blocking.length ? ' bad' : ' success')}>
                      {row.blocking.length}
                    </span>
                    <ChevronRight size={15} />
                  </button>
                ))}
                {!visible.length && <p className="empty">No scenarios match this filter.</p>}
              </div>
            </section>
            {selected && (
              <section className="card gateDetail" aria-label="Selected scenario evidence">
                <div className="panelHead">
                  <div>
                    <h2>Scenario evidence</h2>
                    <p className="muted">{scenarioName(selected.faults)}</p>
                  </div>
                </div>
                <div className="details gateEvidence">
                  <div className="availability">
                    {[
                      ['Before', selected.before],
                      ['After', selected.after],
                    ].map(([text, value]) => {
                      const summary = value as GateScenario['before']
                      return (
                        <div key={String(text)}>
                          <div>
                            <span>{String(text)}</span>
                            <strong>
                              {summary.passed}/{summary.total}
                            </strong>
                          </div>
                          <div className="availabilityTrack">
                            <div
                              style={{
                                width:
                                  (summary.total ? (summary.passed / summary.total) * 100 : 0) +
                                  '%',
                              }}
                            />
                          </div>
                        </div>
                      )
                    })}
                  </div>
                  {selected.regressions.length > 0 && (
                    <p className="badBox">
                      <strong>
                        {selected.regressions.length} newly failing requirement
                        {selected.regressions.length === 1 ? '' : 's'}
                      </strong>
                    </p>
                  )}
                  {removedSafeguards.length > 0 && (
                    <p className="badBox">Removed safeguards · {removedSafeguards.join(', ')}</p>
                  )}
                  {selected.rerouted.length > 0 && (
                    <p>{selected.rerouted.length} requirements rerouted.</p>
                  )}
                  {selected.issues.map((issue) => (
                    <details
                      className="gateIssue"
                      key={issue.id}
                      open={selected.regressions.includes(issue.id) || undefined}
                    >
                      <summary>
                        <span
                          className={'pill ' + (selected.blocking.includes(issue.id) ? 'bad' : '')}
                        >
                          {selected.regressions.includes(issue.id)
                            ? 'New'
                            : selected.blocking.includes(issue.id)
                              ? 'Blocking'
                              : 'Existing'}
                        </span>
                        {issue.label}
                      </summary>
                      <p>{issue.reason}</p>
                      {issue.fix && <p className="advice">{issue.fix}</p>}
                      {!!issue.steps?.length && (
                        <ol>
                          {issue.steps.map((step, i) => (
                            <li key={i}>{step}</li>
                          ))}
                        </ol>
                      )}
                    </details>
                  ))}
                  {!selected.issues.length && !selected.blocking.length && (
                    <p className="successBox">
                      <CheckCircle2 size={17} /> No failed candidate checks in this scenario.
                    </p>
                  )}
                  {inputs && (
                    <button
                      className="secondary noPrint"
                      onClick={() => inspect(inputs.before, inputs.after, selected)}
                    >
                      <CircuitBoard size={16} /> Open proposed trace
                    </button>
                  )}
                </div>
              </section>
            )}
          </div>
          <section className="card corrections">
            <div className="panelHead">
              <div>
                <h2>
                  <Wand2 size={18} /> Verified correction candidates
                </h2>
                <p className="muted">
                  {report.correction_trials} change{report.correction_trials === 1 ? '' : 's'}{' '}
                  considered for retesting
                </p>
              </div>
            </div>
            {report.corrections.length ? (
              report.corrections.map((c, i) => (
                <div className="correctionRow" key={i}>
                  <div>
                    <strong>{c.label}</strong>
                    <p className="muted">
                      {c.path} · {c.restored.reduce((n, r) => n + r.checks.length, 0)} resolved
                      violations · {c.remaining_regressions} remaining gate violations
                    </p>
                  </div>
                  <div className="actions noPrint">
                    <button className="secondary" disabled={busy} onClick={() => edit(c.topology)}>
                      Inspect draft
                    </button>
                    <button
                      disabled={busy}
                      className="primary"
                      onClick={() => void run(c.topology, 'Corrected proposal')}
                    >
                      Retest correction
                    </button>
                  </div>
                </div>
              ))
            ) : (
              <p className="empty">No single-change restoration improved the tested regressions.</p>
            )}
          </section>
          <p className="muted reportFoot">
            RouteProof {report.engine_version} · Results apply to this modeled topology and fault
            coverage.
          </p>
        </>
      ) : (
        <div className="card gateIntro">
          <div className="gateArt">
            <ShieldCheck size={50} />
          </div>
          <div>
            <h2>Catch hidden redundancy loss</h2>
            <p>
              Try the backup-route removal proposal. Normal checks can still pass when a future link
              failure will break replies. The gate tests both snapshots and reports the evidence.
            </p>
            <button
              disabled={busy || !examples.length}
              className="secondary"
              onClick={() => {
                setBase('example:campus')
                setProposal('example:backup-route-removed')
                setMaxFaults(1)
              }}
            >
              <GitCompareArrows size={16} /> Load demonstration
            </button>
          </div>
        </div>
      )}
    </section>
  )
}
