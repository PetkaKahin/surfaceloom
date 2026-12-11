#!/usr/bin/env bash
set -euo pipefail

source_file=${BASH_SOURCE[0]:-}
if [[ -n $source_file && -f $source_file ]]; then
    project_dir=$(cd -- "$(dirname -- "$source_file")" && pwd)
    if [[ -f $project_dir/install.py && -d $project_dir/surfaceloom ]]; then
        exec python3 -B "$project_dir/install.py" "$@"
    fi
fi

if [[ $# -ne 1 || -z $1 || $1 == -* ]]; then
    printf '%s\n' 'Usage: bash install.sh [repository-url]' >&2
    exit 2
fi

checkout=$(mktemp -d)
trap 'rm -rf -- "$checkout"' EXIT
git clone --depth 1 -- "$1" "$checkout"
python3 -B "$checkout/install.py"
