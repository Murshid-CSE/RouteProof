import { useState } from 'react'
import { Download, FlaskConical, Plus, Save, Upload, X } from 'lucide-react'
import { download } from './api'
import {
  failures,
  targets,
  type Failure,
  type Kind,
  type Topology,
} from './model'

export function Simulator({
  topology,
  submit,
  combined,
  publicDemo,
}: {
  topology: Topology
  submit: (f: Failure) => void
  combined?: (faults: Failure[]) => void
  publicDemo: boolean
}) {
  const [kind, setKind] = useState<Kind>('router')
  const [queued, setQueued] = useState<Failure[]>([])
  const [selectedTarget, setSelectedTarget] = useState('')
  const options = targets(topology, kind)
  const target = options.some(([id]) => id === selectedTarget) ? selectedTarget : options[0]?.[0] ?? ''
  const duplicate = queued.some((f) => f.kind === kind && f.target === target)
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        const fault = { kind, target }
        if (queued.length && combined) combined([...queued, fault])
        else submit(fault)
      }}
    >
      <p>
        Apply one or two simultaneous faults to a copy of this snapshot.{' '}
        {publicDemo
          ? 'The report stays in this tab until you leave or reload.'
          : 'The result will be saved in Reports.'}
      </p>
      <label>
        Failure type
        <select value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
          {Object.entries(failures).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label>
        Target
        <select aria-label="Target" required key={kind} name="target" value={target} onChange={(e) => setSelectedTarget(e.target.value)} disabled={!options.length}>
          {options.map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </label>
      {!options.length && (
        <p>No eligible targets. Select a different failure type.</p>
      )}
      {queued.map((fault, index) => <div key={index} className="scenario queuedFault"><strong>{failures[fault.kind]} · {fault.target}</strong><button className="icon" type="button" title="Remove queued fault" aria-label="Remove queued fault" onClick={() => setQueued([])}><X size={16}/></button></div>)}
      {combined && queued.length === 0 && <button className="secondary" type="button" disabled={!target} onClick={() => setQueued([{ kind, target }])}><Plus size={16}/> Add another fault</button>}
      {duplicate && <p>Choose a distinct second fault.</p>}
      {!!queued.length && <p className="muted">Combined simulations are read-only previews. Export the report to retain evidence.</p>}
      <button className="primary" disabled={!options.length || duplicate}>
        <FlaskConical size={17} />
        Run simulation
      </button>
    </form>
  )
}

export function Editor({
  project,
  initial,
  save,
}: {
  project: boolean
  initial: Topology
  save: (name: string, topology: Topology) => void
}) {
  const [raw, setRaw] = useState(() => JSON.stringify(initial, null, 2))
  const [error, setError] = useState('')
  const [reading, read] = useState(false)
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        setError('')
        const name = new FormData(e.currentTarget).get('name') as string
        try {
          save(name, JSON.parse(raw))
        } catch (err) {
          setError('Invalid JSON. ' + String(err))
        }
      }}
    >
      <label>
        {project ? 'Project' : 'Snapshot'} name
        <input
          required
          maxLength={100}
          name="name"
          placeholder={
            project ? 'e.g. Training lab' : 'e.g. Replace primary uplink'
          }
        />
      </label>
      <div className="split">
        <strong>Topology JSON</strong>
        <div className="inline">
          <label className="file">
            <Upload size={15} />
            Import JSON
            <input
              type="file"
              accept=".json,application/json"
              aria-label="Import JSON"
              onChange={async (e) => {
                const file = e.target.files?.[0]
                if (!file) return
                if (file.size > 2 * 1024 * 1024) {
                  setError('Choose a JSON file smaller than 2 MiB.')
                  e.target.value = ''
                  return
                }
                read(true)
                setError('')
                try {
                  setRaw(await file.text())
                } catch {
                  setError(
                    'Could not open this file. Choose a readable JSON file.',
                  )
                } finally {
                  read(false)
                }
              }}
            />
          </label>
          <button
            type="button"
            className="textButton"
            onClick={() => download('topology', initial)}
          >
            <Download size={15} />
            Original
          </button>
        </div>
      </div>
      <textarea
        className="editor"
        spellCheck={false}
        aria-label="Topology JSON"
        value={raw}
        onChange={(e) => setRaw(e.target.value)}
        required
      />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button className="primary" disabled={reading}>
        <Save size={16} />
        {project ? 'Create project' : 'Save snapshot'}
      </button>
    </form>
  )
}
