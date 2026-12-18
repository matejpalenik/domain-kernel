#!/usr/bin/env bash
set -euo pipefail

if (( $# > 1 )); then
    echo "Usage: bash check.sh [/path/to/tla2tools.jar]" >&2
    exit 2
fi
scratch="$(mktemp -d "${TMPDIR:-/tmp}/dk-evidence.XXXXXX")"
trap 'rm -rf -- "$scratch"' EXIT
jar="${1:-$scratch/tla2tools.jar}"
if (( $# == 0 )); then
    curl --fail --silent --show-error --location --proto '=https' --retry 2 \
        https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar -o "$jar"
fi
jar="$(cd "$(dirname "$jar")" && pwd)/$(basename "$jar")"
digest="$(shasum -a 256 "$jar")"
if [[ ${digest%% *} != 936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88 ]]; then
    echo "Expected the official TLA+ Tools v1.7.4 jar." >&2
    exit 1
fi
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
check_model() {
    local config="$1"
    shift
    "${JAVA_HOME:+$JAVA_HOME/bin/}java" -cp "$jar" tlc2.TLC -workers 1 \
        -metadir "$scratch/states-$(basename "$config")" -config "$config" "$@" EvidenceReader
}
check_model intact.cfg

# Stop at the first trace for each target instead of enumerating all violating states.
for goal in NoOverlap NoFullUse NoRenewedIssue NoInterruptedRead NoTakeoverInFlight NoRecovery; do
    cp intact.cfg "$scratch/$goal.cfg"
    printf '\nINVARIANT %s\n' "$goal" >> "$scratch/$goal.cfg"
    if check_model "$scratch/$goal.cfg" > "$scratch/$goal.log" 2>&1 ||
        ! grep -Fq "Invariant $goal is violated." "$scratch/$goal.log"; then
        tail -40 "$scratch/$goal.log" >&2
        exit 1
    fi
    echo "Reached counterexample to $goal."
done

for guard in AtomicBudget FinalGuard NewNamespace; do
    sed "s/$guard = TRUE/$guard = FALSE/" intact.cfg > "$scratch/$guard.cfg"
    if check_model "$scratch/$guard.cfg" > "$scratch/$guard.log" 2>&1; then
        echo "TLC failed to detect a disabled $guard." >&2
        exit 1
    fi
    grep -E 'Error:|^State .*: <' "$scratch/$guard.log"
    if [[ $guard == AtomicBudget ]]; then
        grep -Fq 'Invariant WithinAllowance is violated.' "$scratch/$guard.log"
    elif [[ $guard == FinalGuard ]]; then
        grep -Eq 'Invariant (NoLateIssue|CurrentOwner) is violated.' "$scratch/$guard.log"
    else
        grep -Fq 'Invariant SeparateNamespace is violated.' "$scratch/$guard.log"
        grep -Eq '^State [0-9]+: <Fresh' "$scratch/$guard.log"
    fi
    grep -Eq '^State [0-9]+: <Publish' "$scratch/$guard.log"
done
