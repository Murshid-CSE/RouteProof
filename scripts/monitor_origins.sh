#!/usr/bin/env bash
set -euo pipefail

public_url=https://routeproof.murshidbinsiraj.workers.dev
incident_title='RouteProof availability incident'
incident_marker='<!-- routeproof-monitor -->'
temp_dir=$(mktemp -d)
trap 'rm -f "$temp_dir/headers" "$temp_dir/body"; rmdir "$temp_dir"' EXIT

probe() {
  local result
  if curl --silent --show-error --fail --connect-timeout 10 --max-time 105 \
      --dump-header "$temp_dir/headers" --output "$temp_dir/body" \
      "$public_url/api/health" &&
    jq -e '.status == "ok"' "$temp_dir/body" >/dev/null; then
    result=$(awk 'tolower($1) == "x-routeproof-origin:" {
      gsub(/\r/, "", $2); print tolower($2)
    }' "$temp_dir/headers")
    case "$result" in
      vercel|render) printf '%s\n' "$result"; return ;;
    esac
  fi
  printf 'unavailable\n'
}

origin=$(probe)
if [[ "$origin" != vercel ]]; then
  sleep 5
  origin=$(probe)
fi
printf 'RouteProof public origin: %s\n' "$origin"

open_incidents=$(gh api --paginate "repos/$GITHUB_REPOSITORY/issues?state=open&per_page=100" \
  --jq '.[] | select(.title == "RouteProof availability incident" and
    ((.body // "") | contains("<!-- routeproof-monitor -->"))) | .number')
incident=$(sed -n '1p' <<< "$open_incidents")

case "$origin" in
  vercel)
    if [[ -n "$incident" ]]; then
      gh issue close "$incident" --repo "$GITHUB_REPOSITORY" \
        --comment 'Recovered: the public Cloudflare URL is serving from Vercel again.'
    fi
    exit 0
    ;;
  render)
    detail='The public demo is healthy on Render. The primary Vercel origin did not serve the health request.'
    ;;
  *)
    detail='The Cloudflare URL did not return a healthy response from either origin within the probe budget.'
    ;;
esac

run_url="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"
if [[ -z "$incident" ]]; then
  gh issue create --repo "$GITHUB_REPOSITORY" --title "$incident_title" \
    --assignee "$GITHUB_REPOSITORY_OWNER" --body "$incident_marker

$detail

- [Public RouteProof demo]($public_url)
- [Availability check]($run_url)

This issue will close automatically after Vercel serves the public health check again."
fi

if [[ "$origin" == unavailable ]]; then
  printf '::error::%s\n' "$detail"
  exit 1
fi
printf '::warning::%s\n' "$detail"
