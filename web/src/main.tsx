import { useState, useEffect, useRef, lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowLeft,
  Box,
  ClipboardList,
  ChevronDown,
  CircleAlert,
  CircleCheck,
  FileText,
  FlaskConical,
  GitBranch,
  GitCompareArrows,
  Layers3,
  LoaderCircle,
  Network as NetworkIcon,
  Plus,
  Moon,
  Sun,
  PlayCircle,
  RotateCcw,
  ShieldCheck,
  Wrench,
  Save,
} from 'lucide-react'
import '@fontsource-variable/inter'
import './styles.css'
import { request, all } from './api'
import {
  failures,
  type Project,
  type Version,
  type HistoryItem,
  type Snapshot,
  type Device,
  type Scenario,
  type Simulation,
  type Preview,
  type Report,
  type RehearsalReport,
  type Topology,
  type Failure,
  type GateScenario,
  scenarioName,
} from './model'
import { Checks, DeviceDetails, GraphDetails, Modal, Changes, Rehearsal } from './Inspect'
import { Editor, Simulator } from './Forms'
import { Versions, Reports, versionName } from './History'
import { Gate } from './Gate'
import { Workbench } from './Workbench'
const Network = lazy(() => import('./Network'))

const tabs = {
  Topology: NetworkIcon,
  'Change gate': ShieldCheck,
  Workbench: Wrench,
  Versions: GitBranch,
  Reports: FileText,
}
type Tab = keyof typeof tabs
type Dialog =
  | 'Simulate failure'
  | 'Graph analysis'
  | 'New project'
  | 'New snapshot'
  | 'Fault rehearsal'
  | 'Guided demo'
  | Device
type Workspace = {
  publicDemo: boolean
  projects: Project[]
  project: Project
  versions: Version[]
  runs: HistoryItem[]
  snapshot: Snapshot
}

function simulationView(run: Simulation): Scenario {
  return {
    ...run,
    title: failures[run.failure.kind] + ' · ' + run.failure.target,
    simulationId: run.id,
  }
}
function App() {
  const [workspace, setWorkspace] = useState<Workspace>()
  const [tab, setTab] = useState<Tab>('Topology')
  const [scenario, setScenario] = useState<Scenario>()
  const [selected, select] = useState<string>()
  const [detail, showDetail] = useState(false)
  const [modal, setModal] = useState<Dialog>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [rehearsal, setRehearsal] = useState<RehearsalReport>()
  const [draft, setDraft] = useState<Topology>()
  const [gateDraft, setGateDraft] = useState<{ label: string; topology: Topology }>()
  const [gateReset, setGateReset] = useState(0)
  const [guidedGate, setGuidedGate] = useState(false)
  const [workbenchBusy, setWorkbenchBusy] = useState(false)
  const [dark, setDark] = useState(() => localStorage.getItem('routeproof-theme') === 'dark')
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('routeproof-theme', dark ? 'dark' : 'light')
  }, [dark])
  const sessionRuns = useRef<Simulation[]>([])

  async function perform(action: () => Promise<void>, closeDialog = true) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      await action()
      if (closeDialog) setModal(undefined)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Request failed. Check the local API.')
    } finally {
      setBusy(false)
    }
  }

  function display(next?: Scenario) {
    setTab('Topology')
    setScenario(next)
    select(undefined)
    showDetail(false)
    window.scrollTo(0, 0)
  }

  async function loadProject(id?: number, snapshotId?: number) {
    const [{ public_demo: publicDemo }, projects] = await Promise.all([
      request<{ public_demo: boolean }>('/capabilities'),
      all<Project>('/projects'),
    ])
    const project = projects.find((p) => p.id === id) ?? projects[0]
    if (!project) throw new Error('No projects found. Restart the API to load the campus sample.')
    const base = '/projects/' + project.id
    const [versions, runs] = await Promise.all([
      all<Version>(base + '/snapshots'),
      publicDemo ? sessionRuns.current : all<HistoryItem>(base + '/simulations'),
    ])
    const demoBaseline = publicDemo ? versions.find((v) => v.parent_id === null)?.id : undefined
    const snapshot = await request<Snapshot>(
      '/snapshots/' + (snapshotId ?? demoBaseline ?? project.latest_id),
    )
    setWorkspace({ publicDemo, projects, project, versions, runs, snapshot })
    setDraft(undefined)
    setGateDraft(undefined)
    setGuidedGate(false)
    setGateReset((v) => v + 1)
    display()
  }

  useEffect(() => {
    void perform(() => loadProject())
  }, [])
  if (!workspace)
    return (
      <div className="initial">
        <img src="/mark.svg" alt="" width={44} />
        {error ? (
          <>
            <p role="alert">{error}</p>
            <button className="primary" onClick={() => perform(() => loadProject())}>
              Retry
            </button>
          </>
        ) : (
          <p role="status">Loading network…</p>
        )}
      </div>
    )

  const active = workspace
  const { publicDemo, projects, project, versions, runs, snapshot } = active
  const topology = scenario?.topology ?? snapshot.topology
  const analysis = scenario?.report.after ?? snapshot.analysis
  const { checks, graph } = analysis
  const failed = checks.filter((c) => !c.passed)
  const current = checks.find((c) => c.id === selected) ?? failed[0] ?? checks[0]
  const showVersion = (id: number) => perform(() => loadProject(project.id, id))

  function save(name: string, data: Topology) {
    void perform(async () => {
      if (modal === 'New project') {
        const created = await request<Project>('/projects', {
          name,
          topology: data,
        })
        await loadProject(created.id)
      } else {
        const created = await request<Snapshot>('/projects/' + project.id + '/snapshots', {
          name,
          topology: data,
          parent_id: snapshot.id,
        })
        const revisedProject = { ...project, latest_id: created.id }
        setWorkspace({
          ...active,
          projects: projects.map((p) => (p.id === project.id ? revisedProject : p)),
          project: revisedProject,
          versions: [created, ...versions],
          snapshot: created,
        })
        display()
      }
    })
  }
  function simulate(failure: Failure) {
    void perform(async () => {
      if (publicDemo) {
        const preview = await request<Preview>(
          '/snapshots/' + snapshot.id + '/simulate-preview',
          failure,
        )
        const run: Simulation = {
          ...preview,
          failure,
          id: (sessionRuns.current[0]?.id ?? 0) + 1,
          snapshot_id: snapshot.id,
          created_at: new Date().toISOString(),
        }
        sessionRuns.current = [run, ...sessionRuns.current].slice(0, 20)
        setWorkspace({ ...active, runs: sessionRuns.current })
        display(simulationView(run))
        return
      }
      const run = await request<Simulation>('/snapshots/' + snapshot.id + '/simulate', failure)
      setWorkspace({ ...active, runs: [run, ...runs] })
      display(simulationView(run))
    })
  }
  function combinedSimulation(faults: Failure[]) {
    void perform(async () => {
      const preview = await request<Preview>('/topology/simulate', { topology, failures: faults })
      display({ ...preview, title: 'Combined fault preview · ' + scenarioName(faults) })
    })
  }
  function inspectGate(before: Topology, after: Topology, row: GateScenario) {
    void perform(async () => {
      const preview = await request<Preview>('/change-gate/scenario', {
        before,
        after,
        faults: row.faults,
      })
      display({ ...preview, title: 'Gate evidence · ' + scenarioName(row.faults) })
      select(row.regressions[0] ?? row.issues[0]?.id)
      showDetail(!!row.issues.length)
    })
  }
  function workbench(value?: Topology) {
    if (value) setDraft(structuredClone(value))
    else if (!draft) setDraft(structuredClone(topology))
    setTab('Workbench')
  }
  function demo() {
    setGateDraft(undefined)
    setGuidedGate(true)
    setGateReset((v) => v + 1)
    setModal(undefined)
    setTab('Change gate')
  }
  function resetDemo() {
    sessionRuns.current = []
    void perform(() => loadProject(project.id, versions.find((v) => v.parent_id === null)?.id))
  }
  function runRehearsal() {
    void perform(async () => {
      setRehearsal(await request<RehearsalReport>('/snapshots/' + snapshot.id + '/rehearsal'))
      setModal('Fault rehearsal')
    }, false)
  }
  function openReport(item: HistoryItem) {
    void perform(async () => {
      const [run, base] = await Promise.all([
        publicDemo
          ? sessionRuns.current.find((run) => run.id === item.id)
          : request<Simulation>('/simulations/' + item.id),
        request<Snapshot>('/snapshots/' + item.snapshot_id),
      ])
      if (!run) throw new Error('This session report is no longer available.')
      setWorkspace({ ...active, snapshot: base })
      display(simulationView(run))
    })
  }
  function compare(before: number, after: number) {
    void perform(async () => {
      if (before === after) throw new Error('Choose two different snapshots.')
      const [report, base, target] = await Promise.all([
        request<Report>('/compare?before=' + before + '&after=' + after),
        request<Snapshot>('/snapshots/' + before),
        request<Snapshot>('/snapshots/' + after),
      ])
      setWorkspace({ ...active, snapshot: base })
      display({
        report,
        topology: target.topology,
        title: 'Compare #' + before + ' → #' + after,
      })
    })
  }
  function rollback(to: number) {
    void perform(async () => {
      const preview = await request<Preview>('/snapshots/' + snapshot.id + '/rollback?target=' + to)
      display({
        ...preview,
        title: 'Rollback preview · #' + snapshot.id + ' → #' + to,
      })
    })
  }
  function open(dialog?: Dialog) {
    if (!busy) {
      setError('')
      setModal(dialog)
    }
  }
  const warning = error && (
    <p className="error" role="alert">
      {error}
    </p>
  )
  return (
    <>
      <header inert={busy || workbenchBusy}>
        <div className="wrap bar">
          <div className="brand">
            <img src="/mark.svg" width={34} height={34} alt="" />
            RouteProof
            <span className="versionTag">2.0</span>
          </div>
          <nav>
            {Object.entries(tabs).map(([name, Icon]) => (
              <button
                key={name}
                aria-current={tab === name ? 'page' : undefined}
                onClick={() => {
                  setError('')
                  if (name === 'Workbench') workbench()
                  else setTab(name as Tab)
                }}
              >
                <Icon size={17} />
                {name}
              </button>
            ))}
          </nav>
          <div className="inline project">
            <button
              className="icon themeButton"
              aria-label={dark ? 'Switch to light theme' : 'Switch to dark theme'}
              title={dark ? 'Switch to light theme' : 'Switch to dark theme'}
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            <label className="picker">
              <Box size={17} />
              <select
                value={project.id}
                aria-label="Project"
                onChange={(e) => perform(() => loadProject(Number(e.target.value)))}
              >
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <ChevronDown size={15} />
            </label>
            {!publicDemo && (
              <button
                className="icon"
                title="New project"
                aria-label="New project"
                onClick={() => open('New project')}
              >
                <Plus />
              </button>
            )}
          </div>
        </div>
      </header>
      <main className="wrap" inert={busy}>
        {!modal && warning}
        {publicDemo && (
          <div className="scenario public-demo">
            <div>
              <strong>Public demo</strong> · Explore synthetic configurations and retain evidence
              with exports.
            </div>
            <button className="textButton" disabled={workbenchBusy} onClick={resetDemo}>
              <RotateCcw size={14} /> Reset demo
            </button>
          </div>
        )}
        {tab === 'Topology' && (
          <>
            <div className="title">
              <div>
                <div className="heading">
                  <h1>
                    {project.name === 'Meridian Campus'
                      ? 'Placement exam readiness'
                      : 'Network readiness'}
                  </h1>
                  {!checks.length ? (
                    <span className="pill">Unchecked</span>
                  ) : failed.length ? (
                    <span className="pill bad">
                      <CircleAlert size={14} />
                      {failed.length} failed
                    </span>
                  ) : (
                    <span className="pill success">
                      <CircleCheck size={14} />
                      Ready
                    </span>
                  )}
                </div>
                <p>
                  {project.name} <span> / </span>{' '}
                  {scenario ? scenario.title : 'Snapshot #' + snapshot.id}
                </p>
              </div>
              <div className="actions">
                {scenario ? (
                  <>
                    <button className="secondary" onClick={() => display()}>
                      <ArrowLeft size={16} />
                      Back to snapshot
                    </button>
                    {!publicDemo && (
                      <button className="primary" onClick={() => open('New snapshot')}>
                        <Save size={16} />
                        Save as snapshot
                      </button>
                    )}
                  </>
                ) : (
                  <>
                    <label className="picker version">
                      <Layers3 size={17} />
                      <select
                        aria-label="Snapshot"
                        value={snapshot.id}
                        onChange={(e) => showVersion(Number(e.target.value))}
                      >
                        {versions.map((v) => (
                          <option key={v.id} value={v.id}>
                            {versions.some((other) => v.id !== other.id && v.name === other.name)
                              ? versionName(v)
                              : v.name}
                          </option>
                        ))}
                      </select>
                      <ChevronDown size={15} />
                    </label>
                    <button className="secondary rehearse" onClick={runRehearsal}>
                      <ClipboardList size={17} />
                      Rehearse faults
                    </button>
                    <button className="primary" onClick={() => open('Simulate failure')}>
                      <FlaskConical size={17} />
                      Simulate failure
                    </button>
                  </>
                )}
              </div>
            </div>
            {!scenario && (
              <div className="overview">
                <div className="card overviewMetric">
                  <span>Policy requirements</span>
                  <strong>
                    {checks.length - failed.length}
                    <small>/{checks.length}</small>
                  </strong>
                  <span>{failed.length ? failed.length + ' failed checks' : 'Checks passing'}</span>
                </div>
                <div className="card overviewMetric">
                  <span>Network assets</span>
                  <strong>{topology.devices.length}</strong>
                  <span>{topology.links.length} modeled links</span>
                </div>
                <div className="card overviewMetric">
                  <span>Physical redundancy</span>
                  <strong>{graph.components.length}</strong>
                  <span>
                    Connected component{graph.components.length === 1 ? '' : 's'} ·{' '}
                    {graph.bridges.length} bridges
                  </span>
                </div>
                <div className="overviewCta">
                  <div>
                    <span className="eyebrow">Change assurance</span>
                    <strong>Will your backup still work?</strong>
                    <p>Test a proposed change against matched failures.</p>
                    <button className="light" onClick={() => open('Guided demo')}>
                      <PlayCircle size={16} /> Guided demo
                    </button>
                  </div>
                  <button
                    className="icon overviewArrow"
                    aria-label="Open change gate"
                    onClick={() => setTab('Change gate')}
                  >
                    <GitCompareArrows />
                  </button>
                </div>
              </div>
            )}
            {scenario && (
              <div className="scenario">
                <strong>
                  {scenario.simulationId ? 'Simulation #' + scenario.simulationId : 'Preview'}
                </strong>
                <span>
                  {scenario.report.regressions.length} regressions ·{' '}
                  {scenario.report.rerouted.length} rerouted · {scenario.report.recoveries.length}{' '}
                  recoveries
                </span>
                <a href="#impact">View impact report ↓</a>
              </div>
            )}
            <div className="dashboard">
              <Suspense
                fallback={
                  <div className="card empty" role="status">
                    Drawing network…
                  </div>
                }
              >
                <Network
                  key={snapshot.id + ':' + (scenario?.title ?? 'baseline')}
                  topology={topology}
                  check={current}
                  failure={scenario?.failure}
                  inspect={open}
                  graph={() => open('Graph analysis')}
                />
              </Suspense>
              <Checks
                checks={checks}
                current={current}
                detail={detail}
                select={(r) => {
                  select(r.id)
                  showDetail(true)
                }}
                back={() => showDetail(false)}
              />
            </div>
            {scenario && (
              <div id="impact">
                <Changes scenario={scenario} />
              </div>
            )}
          </>
        )}
        {tab === 'Versions' && (
          <Versions
            versions={versions}
            current={snapshot}
            load={showVersion}
            create={
              publicDemo
                ? undefined
                : () => {
                    setScenario(undefined)
                    open('New snapshot')
                  }
            }
            compare={compare}
            rollback={rollback}
          />
        )}
        {tab === 'Reports' && <Reports runs={runs} open={openReport} publicDemo={publicDemo} />}
        <div hidden={tab !== 'Change gate'}>
          <Gate
            key={project.id + ':' + gateReset}
            current={snapshot}
            versions={versions}
            draft={gateDraft}
            guided={guidedGate}
            inspect={inspectGate}
            edit={workbench}
          />
        </div>
        {draft && (
          <div hidden={tab !== 'Workbench'}>
            <Workbench
              draft={draft}
              change={setDraft}
              onBusy={setWorkbenchBusy}
              validate={(preview) => display({ ...preview, title: 'Validated workbench draft' })}
              gate={(topology) => {
                setGateDraft({ label: 'Workbench revision', topology })
                setTab('Change gate')
              }}
              save={publicDemo ? undefined : save}
            />
          </div>
        )}
      </main>
      {modal && (
        <Modal
          title={typeof modal === 'string' ? modal : modal.label}
          close={() => open()}
          large={modal === 'New project' || modal === 'New snapshot' || modal === 'Fault rehearsal'}
        >
          {warning}
          {busy && <p role="status">Processing…</p>}
          <div inert={busy}>
            {typeof modal !== 'string' ? (
              <DeviceDetails
                device={modal}
                topology={topology}
                activeRoutes={analysis.routing_tables?.[modal.id]}
              />
            ) : modal === 'Simulate failure' ? (
              <Simulator
                topology={topology}
                submit={simulate}
                combined={combinedSimulation}
                publicDemo={publicDemo}
              />
            ) : modal === 'Graph analysis' ? (
              <GraphDetails graph={graph} topology={topology} />
            ) : modal === 'Fault rehearsal' && rehearsal ? (
              <Rehearsal
                report={rehearsal}
                snapshotId={snapshot.id}
                checks={checks}
                simulate={simulate}
              />
            ) : modal === 'Guided demo' ? (
              <div className="details guide">
                <p>See why a healthy topology can hide the loss of a backup return route.</p>
                <ol>
                  <li>
                    <strong>Compare configurations.</strong> Open the gate with the baseline and
                    backup-route removal proposal. Select Validate change.
                  </li>
                  <li>
                    <strong>Inspect the primary cable failure.</strong> Check the before/after
                    counts and expand the new return-path failures.
                  </li>
                  <li>
                    <strong>Verify the correction.</strong> Retest the restored route to confirm the
                    introduced regressions disappear. Open the scenario trace to see the modeled
                    forwarding hops.
                  </li>
                </ol>
                <button className="primary" onClick={demo}>
                  <PlayCircle size={17} /> Start demo
                </button>
              </div>
            ) : (
              <Editor project={modal === 'New project'} initial={topology} save={save} />
            )}
          </div>
        </Modal>
      )}
      {busy && !modal && (
        <div className="busy" role="status">
          <LoaderCircle />
          Loading…
        </div>
      )}
    </>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
