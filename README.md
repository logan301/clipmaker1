# clipmaker1

Send Claude a Twitch VOD link (or `/clip <link>`) and it cuts vertical TikTok clips.

- `clipvod.py`: VOD link -> transcript, screams list, vertical clips with captions (uses ai-clipping-skill).
- `hfstyle.py`: restyles a finished clip with HyperFrames (hook card + follow card; `hfstyle.py selftest` checks it).
- `ragefx.py`: laser-eye rage effect and deep voice, only over spans where the streamer is really screaming.
- `SKILL.md`: the `/clip` workflow Claude follows.
- `install.sh`: installs everything in a fresh cloud session (run by the environment's setup script).
- `clips/`: finished clips, so Buffer can fetch them by link to post on TikTok.
- `seen.txt`: Jynxzi VOD ids already clipped (or skipped). The scheduled check clips any newer VOD and adds it here.
