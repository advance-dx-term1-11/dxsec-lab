#!/usr/bin/env bash
# 演習2のハーネスを置き、プルリクエストを作ります
set -euo pipefail
cd ~/environment/dxsec-lab
git switch main -q && git pull -q
git switch -c harness 2>/dev/null || git switch harness
bash exercises/05-harness/install.sh
files=(
  AGENTS.md docs/{security,testing}.md scripts/{check.sh,semgrep-rules.yml}
  .codex/config.toml .codex/hooks/{pre_tool_use,stop_check}.py
  .pre-commit-config.yaml .github/workflows/app-ci.yml app/指示文.txt
)
git add -- "${files[@]}"
if ! git diff --cached --quiet -- "${files[@]}"; then
  git commit --only -m "ハーネスを追加" -- "${files[@]}"
fi
if git diff --quiet main...HEAD; then
  echo "main との差分がないため、PRを作成できません。" >&2
  exit 1
fi
git push -u origin harness
url=$(gh pr list --base main --head harness --state open --json url --jq '.[0].url // empty')
if [[ -z "$url" ]]; then
  url=$(gh pr create --fill --base main --head harness)
fi
echo "ブラウザでPRを開き、app-ci が成功してから統合してください。"
echo "$url"
