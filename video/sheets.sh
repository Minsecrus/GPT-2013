# 把某个场景的全部定格图拼成若干张总览：bash sheets.sh <场景>
d="$(dirname "$0")/out/$1"; cd "$d/stills" || exit 1; rm -f ../sheet-*.png list-*.txt
ls *.png | sort -n | split -l 30 -d - list- ; for l in list-??; do sed "s#.*#file '&'\nduration 1#" "$l" > "$l.txt"; rm "$l"; ffmpeg -y -v error -f concat -safe 0 -i "$l.txt" -vf "fps=1,scale=480:-1,tile=5x6:padding=6:color=0x555555" -frames:v 1 "../sheet-${l#list-}.png" & done; wait
ls ../sheet-*.png; ls *.png | wc -l
