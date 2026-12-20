import { Download, FileText, GitCompare, History, Plus } from 'lucide-react'
import { download } from './api'
import {
  failures,
  type HistoryItem,
  type Version,
  type Snapshot,
} from './model'

const stamp = (time: string) => new Date(time).toLocaleString()
export const versionName = (v: Version) => '#' + v.id + ' · ' + v.name

export function Versions({
  versions,
  current,
  load,
  create,
  compare,
  rollback,
}: {
  versions: Version[]
  current: Snapshot
  load: (id: number) => void
  create?: () => void
  compare: (before: number, after: number) => void
  rollback: (to: number) => void
}) {
  const options = versions.map((v) => (
    <option key={v.id} value={v.id}>
      {versionName(v)}
    </option>
  ))
  return (
    <>
      <div className="title">
        <div>
          <h1>Versions</h1>
          <p>Current snapshot · {versionName(current)}</p>
        </div>
        <div className="actions">
          <button
            className="secondary"
            onClick={() => download('snapshot-' + current.id, current.topology)}
          >
            <Download size={16} />
            Export JSON
          </button>
          {create && (
            <button className="primary" onClick={create}>
              <Plus size={17} />
              New snapshot
            </button>
          )}
        </div>
      </div>
      {versions.length > 1 ? (
        <form
          className="card compare"
          key={current.id}
          onSubmit={(e) => {
            e.preventDefault()
            const data = new FormData(e.currentTarget)
            compare(Number(data.get('before')), Number(data.get('after')))
          }}
        >
          <label>
            Before
            <select
              name="before"
              defaultValue={current.parent_id ?? current.id}
            >
              {options}
            </select>
          </label>
          <label>
            After
            <select
              name="after"
              defaultValue={
                current.parent_id
                  ? current.id
                  : versions.find((v) => v.id !== current.id)?.id
              }
            >
              {options}
            </select>
          </label>
          <button className="primary">
            <GitCompare size={17} />
            Compare
          </button>
        </form>
      ) : (
        <p className="card empty">
          Save another snapshot to compare changes and preview a rollback.
        </p>
      )}
      <section className="card">
        <div className="panelHead">
          <h2>Snapshot history</h2>
        </div>
        {versions.map((v) => (
          <div className="history" key={v.id}>
            <div>
              <strong>{versionName(v)}</strong>
              <p>
                {stamp(v.created_at)} ·{' '}
                {v.parent_id ? 'Based on #' + v.parent_id : 'Initial version'}
              </p>
            </div>
            <div className="actions">
              {v.id < current.id && (
                <button className="textButton" onClick={() => rollback(v.id)}>
                  <History size={16} />
                  Preview rollback
                </button>
              )}
              {v.id === current.id ? (
                <span className="pill">Current</span>
              ) : (
                <button className="secondary" onClick={() => load(v.id)}>
                  Open
                </button>
              )}
            </div>
          </div>
        ))}
      </section>
    </>
  )
}

export function Reports({
  runs,
  open,
  publicDemo,
}: {
  runs: HistoryItem[]
  open: (r: HistoryItem) => void
  publicDemo: boolean
}) {
  return (
    <>
      <div className="title">
        <div>
          <h1>Reports</h1>
          <p>
            {publicDemo
              ? 'Up to 20 reports from this tab. Download a report to keep it.'
              : 'Saved simulations across all snapshots in this project.'}
          </p>
        </div>
      </div>
      <section className="card">
        <div className="panelHead">
          <h2>Simulation history</h2>
        </div>
        {!runs.length && (
          <p className="empty">
            Run a failure simulation on the topology to save your first impact
            report.
          </p>
        )}
        {runs.map((r) => (
          <div key={r.id} className="history">
            <div>
              <strong>
                #{r.id} · {failures[r.failure.kind]} · {r.failure.target}
              </strong>
              <p>
                Snapshot #{r.snapshot_id} · {stamp(r.created_at)}
              </p>
            </div>
            <button className="secondary" onClick={() => open(r)}>
              <FileText size={16} />
              View report
            </button>
          </div>
        ))}
      </section>
    </>
  )
}
