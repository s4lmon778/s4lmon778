# Profile card sources

The cards are self-contained SVG images for the profile README. They contain no scripts or external requests.

- LinkedIn logo: official blue `[in]` PNG, unchanged, from https://brand.linkedin.com/downloads (the official `in-logo.zip` download).
- Handshake icon: official app icon from https://joinhandshake.com/handshake-app-icon.svg, linked by Handshake's https://joinhandshake.com/career-centers/marketing-toolkit/ page. The brand colors and shape are preserved.
- Featured song and album cover: Cutty Ranks, **Limb by Limb**, from https://music.apple.com/us/album/limb-by-limb/347270201?i=347270241. The README links to the song; it does not autoplay audio. The visualizer is a decorative animation, not measured audio or live listening status.
- Project demonstrations: captures of the public https://s4lmon778.github.io/SpeedGate/ and https://s4lmon778.github.io/JARofDreams/ interfaces. The SpeedGate card crossfades between Send and Receive modes; the JARofDreams card embeds the recorded globe movement.

The toolbox already contains VS Code, Codex, Claude Code, ChatGPT, DeepSeek, and Muse Spark once each, in `EDITORS & AI COMPANIONS`. Removing the standalone intro row does not duplicate those tools.

The clock and banner rendering are unchanged. `clock/activity_chart.py` adds the
expanded public sparkline, using the same anonymous calendar data. The scheduled
renderer publishes it as `spark-depth.svg` while preserving the old clock, floor,
and sparkline addresses.
