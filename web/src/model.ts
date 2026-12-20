export type Device = {
  id: string
  label: string
  kind: 'endpoint' | 'router' | 'switch'
  up: boolean
  interfaces: { name: string; ip: string | null; vlan: number; up: boolean }[]
  routes: { prefix: string; via: string; metric: number; port: string }[]
  services: string[]
  ospf?: boolean
  x: number | null
  y: number | null
}

export type PolicyCheck = {
  id: string
  label: string
  source: string
  destination: string
  service: string
  expect: 'permit' | 'deny'
}

export type Dependency = {
  destination: string
  service: string
  requires_destination: string
  requires_service: string
}

export type Link = {
  id: string
  a: string
  b: string
  up: boolean
  cost: number
}
export type Topology = {
  devices: Device[]
  links: Link[]
  rules: {
    at: string
    source: string
    destination: string
    service: string | null
    action: string
    port?: string | null
    direction?: 'in' | 'out' | null
  }[]
  checks: PolicyCheck[]
  dependencies?: Dependency[]
}

export type DependencyTrace = {
  destination: string
  service: string
  forward: string[]
  reverse: string[]
  forward_links: string[]
  reverse_links: string[]
  forward_reason: string
  reverse_reason?: string | null
  reason: string
  passed: boolean
}

export type Result = {
  id: string
  label: string
  source: string
  destination: string
  service: string
  expect: 'permit' | 'deny'
  passed: boolean
  reason: string
  fix: string
  forward: string[]
  reverse: string[]
  steps: string[]
  forward_links: string[]
  reverse_links: string[]
  forward_reason?: string | null
  reverse_reason?: string | null
  dependency_paths?: DependencyTrace[]
}

export type Analysis = {
  routing_tables?: Record<
    string,
    {
      prefix: string
      port: string
      via: string | null
      metric: number
      protocol: 'connected' | 'static' | 'ospf'
    }[]
  > | null
  graph: {
    components: string[][]
    bridges: string[][]
    articulations: string[]
    distances: Record<string, number>
    bfs: string[]
    dfs: string[]
  }
  checks: Result[]
}
export type Report = {
  engine_version: string | null
  before: Analysis
  after: Analysis
  diff: string[]
  regressions: string[]
  recoveries: string[]
  rerouted: string[]
  added: string[]
  removed: string[]
}
export type Project = { id: number; name: string; latest_id: number }
export type Version = {
  id: number
  name: string
  parent_id: number | null
  created_at: string
}
export type Snapshot = Version & {
  project_id: number
  topology: Topology
  analysis: Analysis
}
export const failures = {
  router: 'Router failure',
  switch: 'Switch failure',
  link: 'Link failure',
  interface: 'Interface failure',
  route: 'Missing route',
  vlan: 'VLAN isolation',
  subnet: 'Incorrect subnet',
  dns: 'DNS service unavailable',
}
export type Kind = keyof typeof failures
export type Failure = { kind: Kind; target: string }
export type GateFault = { kind: Kind | 'interface'; target: string; attachments?: string[] }
export type GateScenario = {
  faults: GateFault[]
  before: { passed: number; total: number; components: number }
  after: { passed: number; total: number; components: number }
  regressions: string[]
  recoveries: string[]
  rerouted: string[]
  added: string[]
  removed: string[]
  blocking: string[]
  issues: Result[]
}
export type Correction = {
  label: string
  path: string
  restored: { faults: GateFault[]; checks: string[] }[]
  remaining_regressions: number
  topology: Topology
}
export type GateReport = {
  engine_version: string
  decision: 'PASS' | 'WARNING' | 'BLOCK'
  reasons: string[]
  max_faults: number
  checks: { before: number; after: number }
  scenarios: GateScenario[]
  corrections: Correction[]
  correction_trials: number
  correction_limit: number
}

export const faultName = (fault: GateFault) =>
  (fault.kind === 'interface' ? 'Interface failure' : failures[fault.kind]) +
  ' · ' +
  fault.target +
  (fault.attachments?.length ? ' (' + fault.attachments.join(' ↔ ') + ')' : '')

export const scenarioName = (faults: GateFault[]) =>
  faults.length ? faults.map(faultName).join(' + ') : 'Normal operation'
export type HistoryItem = {
  id: number
  snapshot_id: number
  failure: Failure
  created_at: string
}
export type Preview = { topology: Topology; report: Report }
export type Simulation = HistoryItem & Preview
export type Scenario = Preview & {
  title: string
  failure?: Failure
  simulationId?: number
}
export type RehearsalReport = {
  engine_version: string
  passed: number
  checks: number
  scenarios: {
    failure: Failure
    components: number
    regressions: string[]
    rerouted: string[]
  }[]
}

export function targets(topology: Topology, kind: Kind): [string, string][] {
  const { devices, links } = topology
  switch (kind) {
    case 'router':
    case 'switch':
      return devices
        .filter((d) => d.kind === kind && d.up)
        .map((d) => [d.id, d.label + ' (' + d.id + ')'])
    case 'link':
      return links.filter((l) => l.up).map((l) => [l.id, l.id + ' · ' + l.a + ' ↔ ' + l.b])
    case 'route':
      return devices.flatMap((d) =>
        d.routes.map(
          (r, i) =>
            [
              d.id + ':' + i,
              d.label + ' · ' + r.prefix + ' via ' + r.via + ' (' + r.port + ')',
            ] as [string, string],
        ),
      )
    case 'interface':
      return devices
        .filter((d) => d.up)
        .flatMap((d) =>
          d.interfaces
            .filter((p) => p.up)
            .map((p) => [d.id + ':' + p.name, d.label + ' · ' + p.name] as [string, string]),
        )
    case 'vlan':
    case 'subnet':
      return devices.flatMap((d) =>
        d.interfaces
          .filter((p) => kind === 'vlan' || p.ip)
          .map(
            (p) =>
              [
                d.id + ':' + p.name,
                d.label + ' · ' + p.name + ' · ' + (kind === 'vlan' ? 'VLAN ' + p.vlan : p.ip),
              ] as [string, string],
          ),
      )
    case 'dns':
      return devices
        .filter((d) => d.services.includes('dns'))
        .map((d) => [d.id, d.label + ' (' + d.id + ')'])
  }
}

export function availablePorts(topology: Topology) {
  return new Set(
    topology.devices.flatMap((d) =>
      d.interfaces.filter((p) => p.up && d.up).map((p) => d.id + ':' + p.name),
    ),
  )
}
