#!/usr/bin/env bash
# Report-only wrapper around `make contract-frontend` for CI.
#
# Type errors in check/frontend-contract.ts are drift between frontend/lib/types.ts and the API contract:
# they are published to the job summary and as a warning annotation, and the script exits 0 so nobody is
# blocked. Anything else (tsc missing, broken tsconfig, a module that no longer resolves) means the check
# itself is broken: the output is printed and the script fails.
#
# Run from the repository root: schemas/check/report.sh
set -uo pipefail

summary="${GITHUB_STEP_SUMMARY:-/dev/stdout}"
check_file="schemas/check/frontend-contract.ts"

output="$(npm --prefix schemas run -s check-frontend 2>&1)"
status=$?
# actions/setup-node registers a "tsc" problem matcher that would turn every line below into an error
# annotation; drift is reported once, as a warning, at the end instead.
[ -n "${GITHUB_ACTIONS:-}" ] && echo "::remove-matcher owner=tsc::"
printf '%s\n' "$output"

if [ "$status" -eq 0 ]; then
  {
    echo "## Frontend types vs API contract"
    echo
    echo "No drift: \`frontend/lib/types.ts\` matches \`schemas/api.gen.ts\`."
  } >>"$summary"
  exit 0
fi

# tsc prints one header line per diagnostic ("file(line,col): error TSxxxx: ..."), followed by indented details.
errors="$(printf '%s\n' "$output" | grep -E '^[^ ].*: error TS[0-9]+:' || true)"
drift="$(printf '%s\n' "$errors" | grep -E '^check/frontend-contract\.ts\([0-9]+,[0-9]+\): error TS[0-9]+:' \
  | grep -v ': error TS2307:' || true)"

if [ -z "$errors" ] || [ "$errors" != "$drift" ]; then
  echo "::error title=frontend contract check is broken::tsc failed for a reason other than type drift (exit $status), see the log above"
  exit "$status"
fi

count="$(printf '%s\n' "$drift" | wc -l | tr -d ' ')"
# For each diagnostic, show the check file's source line: it names the frontend type (F.*) and the API one (S[...]).
types="$(printf '%s\n' "$drift" | sed -E 's/^check\/frontend-contract\.ts\(([0-9]+),.*/\1/' | while read -r line; do
  echo "- line ${line}: \`$(sed -n "${line}p" "$check_file" | sed -E 's/^export const //; s/;$//')\`"
done)"

{
  echo "## Frontend types vs API contract: ${count} drift(s)"
  echo
  echo "\`frontend/lib/types.ts\` disagrees with what the API returns or accepts (\`schemas/api.gen.ts\`)."
  echo "Report only: this does not block the PR. Reproduce locally with \`make contract-frontend\`."
  echo
  printf '%s\n' "$types"
  echo
  echo '```'
  printf '%s\n' "$output"
  echo '```'
} >>"$summary"

# Annotation data must escape %, CR and LF.
message="$(printf '%s\n' "${count} drift(s) between frontend/lib/types.ts and schemas/api.gen.ts (details in the job summary):" "$types")"
message="${message//'%'/%25}"
message="${message//$'\r'/%0D}"
message="${message//$'\n'/%0A}"
echo "::warning title=frontend types drift from the API contract::${message}"
exit 0
