#!/bin/bash
set -euo pipefail

project="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
root="$(dirname -- "$project")"
output="$project/dist"
app="$output/다된다 유니버셜.app"
swift_args=(--package-path "$project" --configuration release --arch arm64 --arch x86_64)

swift build "${swift_args[@]}"
binary_dir="$(swift build "${swift_args[@]}" --show-bin-path)"
tools="$app/Contents/Resources/PhoneSetup"
mkdir -p "$app/Contents/MacOS" "$tools"
install -m 0755 "$binary_dir/DadoendaUniversal" "$app/Contents/MacOS/DadoendaUniversal"
install -m 0644 "$project/Info.plist" "$app/Contents/Info.plist"
git -C "$root" ls-files -z -- bin/phone phone | /usr/bin/rsync -a --from0 --files-from=- "$root/" "$tools/"
skill="phone/skills/dadoenda-universal/SKILL.md"
if ! /usr/bin/cmp -s "$root/$skill" "$tools/$skill"; then
    echo "유니버셜 스킬을 앱에 포함하지 못했습니다 ($skill)." >&2
    exit 1
fi
find "$tools" -type d -name __pycache__ -prune -exec rm -rf {} +
/usr/bin/codesign --force --sign - "$app"
/usr/bin/codesign --verify --strict "$app"
printf '%s\n' "$app"
