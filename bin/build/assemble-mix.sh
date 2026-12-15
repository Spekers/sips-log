#!/usr/bin/env bash

set -e
cd "$(dirname "$0")"/../../
source ./bin/build/vars.sh

MIX_PATH="$1"
OUT_FILE="$2"
MIX_NAME=$(basename "$MIX_PATH")
MIX_FRONT_MATTER=$(sed -n '2,/^---$/{ /^---$/d; p; }' "$MIX_PATH")
MIX_TIMEZONE=$(echo "$MIX_FRONT_MATTER" | jq -r .timezone)
MIX_TIMESTAMP=$(echo "$MIX_NAME" | cut -d- -f1)
MIX_DATE=$(TZ="$MIX_TIMEZONE" date -d @"$MIX_TIMESTAMP" +"%A %B %-d, %Y")
MIX_COVER=$(echo "$MIX_FRONT_MATTER" | jq -r .cover)
MIX_MIXCLOUD=$(echo "$MIX_FRONT_MATTER" | jq -r '.mixcloud // empty')
# "youtube": "<video id or link>" embeds a YouTube video instead of Mixcloud.
# "youtube": "" publishes the page without a player until the video is up.
MIX_HAS_YOUTUBE=$(echo "$MIX_FRONT_MATTER" | jq -r 'has("youtube")')
MIX_YOUTUBE=$(echo "$MIX_FRONT_MATTER" | jq -r '.youtube // empty')
# Accept a share link (youtu.be/ID, youtube.com/watch?v=ID, /live/ID, ...) as well as a bare ID.
MIX_YOUTUBE=$(echo "$MIX_YOUTUBE" | sed -E \
	-e 's#^.*[?&]v=([A-Za-z0-9_-]{11}).*$#\1#' \
	-e 's#^https?://[^/]+/(embed/|live/|shorts/)?([A-Za-z0-9_-]{11})([?&\#/].*)?$#\2#')

if [ -n "$MIX_YOUTUBE" ] && ! echo "$MIX_YOUTUBE" | grep -Eq '^[A-Za-z0-9_-]{11}$'; then
	echo "$MIX_PATH: can't find a YouTube video id in the \"youtube\" key" >&2
	exit 1
fi

if [ -z "$MIX_MIXCLOUD" ] && [ "$MIX_HAS_YOUTUBE" != "true" ]; then
	echo "$MIX_PATH has no mixcloud key, push it first: ./bin/author/push-mix.sh $MIX_PATH <audio> <cover>" >&2
	echo "(or add a \"youtube\" key to the front matter for a YouTube-hosted mix)" >&2
	exit 1
fi

if [ -n "$MIX_MIXCLOUD" ]; then
	MIX_PLAYER_HTML='	<div class="window">
		<div class="title-bar"><div class="title-bar-text">Windows Media Player</div></div>
		<div class="window-body player">
			<iframe class="mix-embed" title="Mixcloud player" allow="encrypted-media" src="https://www.mixcloud.com/widget/iframe/?hide_cover=1&hide_artwork=1&mini=1&feed='"$MIX_MIXCLOUD"'"></iframe>
			<script defer src="https://widget.mixcloud.com/media/js/widgetApi.js"></script>
			<script defer src="/mix.min.js"></script>
		</div>
	</div>'
elif [ -n "$MIX_YOUTUBE" ]; then
	MIX_PLAYER_HTML='	<div class="window">
		<div class="title-bar"><div class="title-bar-text">Windows Media Player</div></div>
		<div class="window-body player">
			<iframe class="mix-embed youtube" title="YouTube player" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin" src="https://www.youtube-nocookie.com/embed/'"$MIX_YOUTUBE"'"></iframe>
		</div>
	</div>'
else
	MIX_PLAYER_HTML=''
fi

# Local covers (e.g. /img/...) get the webp the build generates next to them.
case "$MIX_COVER" in
	/*.png|/*.jpg|/*.jpeg)
		MIX_COVER_HTML="			<picture>
				<source type=\"image/webp\" srcset=\"${MIX_COVER%.*}.webp\"/>
				<img class=\"cover\" src=\"$MIX_COVER\" alt=\"★MIX_TITLE★ cover\"/>
			</picture>"
		;;
	*)
		MIX_COVER_HTML="			<img class=\"cover\" src=\"$MIX_COVER\" alt=\"★MIX_TITLE★ cover\"/>"
		;;
esac

mkdir -p "$(dirname "$OUT_FILE")"

BODY=$(./bin/build/strip-front-matter.sh "$MIX_PATH")

MIX_TITLE=$(echo "$BODY" | sed -n -e '/^---$/{n;p}' | head -n1 | sed 's/^#[ ]*//' | pandoc --from=markdown --to=html | sed -e 's#<p>##g' -e 's#</p>##g' | tr -d '\n')
# Fall back: title is the first H1 line in body
MIX_TITLE=$(echo "$BODY" | grep -m1 '^# ' | sed 's/^#[ ]*//')
MIX_TITLE_NOHTML=$MIX_TITLE
MIX_TITLE_SED=$(echo "$MIX_TITLE_NOHTML" | sed 's/[\/&]/\\&/g')

extract_section() {
	local section="$1"
	echo "$BODY" | awk -v s="$section" '
		/^## / { in_s = ($0 == "## " s) ? 1 : 0; next }
		in_s { print }
	'
}

DESCRIPTION_MD=$(extract_section "Description")
TRACKLIST_MD=$(extract_section "Tracklist")

SHOW_NOTES_MD=$(extract_section "Show Notes")

DESCRIPTION_HTML=$(echo "$DESCRIPTION_MD" | pandoc --from=markdown --to=html)

if [ -n "$(echo "$SHOW_NOTES_MD" | tr -d '[:space:]')" ]; then
	# hard_line_breaks keeps each **heading** on its own line above its paragraph
	SHOW_NOTES_HTML="	<div class=\"window\">
		<div class=\"title-bar\"><div class=\"title-bar-text\">Show Notes</div></div>
		<div class=\"window-body show-notes\">
$(echo "$SHOW_NOTES_MD" | pandoc --from=markdown+hard_line_breaks --to=html)
		</div>
	</div>"
else
	SHOW_NOTES_HTML=''
fi

TRACKLIST_HTML=$(echo "$TRACKLIST_MD" | awk '
	/^[[:space:]]*-[[:space:]]+[0-9]+:[0-9]+/ {
		line = $0
		sub(/^[[:space:]]*-[[:space:]]+/, "", line)
		# split timestamp and rest
		ts = line
		sub(/[[:space:]].*$/, "", ts)
		rest = line
		sub(/^[^[:space:]]+[[:space:]]+((—|-)[[:space:]]+)?/, "", rest)
		printf "<li><span class=\"ts\">%s</span><span>%s</span></li>\n", ts, rest
		next
	}
	# tracks without a timestamp yet
	/^[[:space:]]*-[[:space:]]+/ {
		line = $0
		sub(/^[[:space:]]*-[[:space:]]+/, "", line)
		printf "<li><span>%s</span></li>\n", line
	}
')

# Build content from template
CONTENT=$(cat ./parts/mix.html)
# Use python for safe replacement (avoids sed escaping hell with URLs and HTML)
CONTENT=$(MIX_TITLE="$MIX_TITLE" \
	MIX_DATE="$MIX_DATE" \
	MIX_COVER_HTML="$MIX_COVER_HTML" \
	MIX_PLAYER="$MIX_PLAYER_HTML" \
	MIX_DESCRIPTION="$DESCRIPTION_HTML" \
	MIX_SHOW_NOTES="$SHOW_NOTES_HTML" \
	MIX_TRACKLIST="$TRACKLIST_HTML" \
	CONTENT="$CONTENT" \
	python3 -c '
import os
c = os.environ["CONTENT"]
# MIX_TITLE last: the cover HTML contains a title placeholder
for k in ["MIX_DATE","MIX_COVER_HTML","MIX_PLAYER","MIX_DESCRIPTION","MIX_SHOW_NOTES","MIX_TRACKLIST","MIX_TITLE"]:
	c = c.replace("★"+k+"★", os.environ[k])
print(c)
')

PAGE_TITLE_SED=$(echo "$MIX_TITLE_NOHTML ⁑ $BLOG_NAME" | sed 's/[\/&]/\\&/g')

COMMENTS_HTML=$(cat ./parts/comments.html)

CONTENT=$(MIX_CONTENT="$CONTENT" COMMENTS_HTML="$COMMENTS_HTML" python3 -c '
import os
print(os.environ["MIX_CONTENT"].replace("★COMMENTS★", os.environ["COMMENTS_HTML"]))
')

echo "$CONTENT" |
sed \
	-e "s/★PAGE_TITLE★/$PAGE_TITLE_SED/g" \
	-e "s/★OG_TITLE★/$MIX_TITLE_SED/g" \
	-e "s/★OG_TYPE★/article/g" \
	-e "s/★TWITTER_CARD_TYPE★/summary/g" \
	-e "/★EXTRA_TAGS★/{
		i <link rel=\"stylesheet\" href=\"https://unpkg.com/98.css\"/>
		i <script src=\"https://challenges.cloudflare.com/turnstile/v0/api.js\" async defer></script>
	}" \
	-e "/★PAGE_CONTENT★/{
		s/★PAGE_CONTENT★//g
		r /dev/stdin
	}" \
	./parts/template.html > "$OUT_FILE"
