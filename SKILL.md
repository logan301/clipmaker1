---
name: clip
description: Turn a Twitch or Kick VOD link into finished vertical TikTok clips. Use when the user pastes a VOD link, types /clip, or asks for clips of a stream.
---
Tool: `python3 /opt/clipmaker/clipvod.py` (cutting by /opt/clipmaker/ai-clipping-skill). Work in /home/user/clips/<vod id>.
1. `clipvod.py scan <link> <dir>` in the background (about 5 min per hour of stream).
2. Read work/transcript.txt and work/peaks.txt. Pick 5 to 8 moments, 20 to 50 s each, that stand alone with a setup and a
   payoff: rage, rants, funny stories, clutch plays. Skip music, other creators' videos and anything that needs context.
   Bar: only moments a stranger would send to a friend: a real laugh, a crazy clutch or multi-kill (1v3+, ace), a huge
   meltdown, a wild story. Never a single routine kill or an ordinary round. Fewer clips beat weak clips.
   End each clip 1 to 2 s after the payoff (his biggest reaction or the punchline): no calm talk or dead screen after it.
   Copy what works: if Buffer is connected, list_posts (includeMetrics) for the last 10 sent TikTok posts and favor
   moments and hook styles like the ones with the most views and the longest average watch time.
3. For each moment run `clipvod.py frame <dir> <time>` and look at the still. Full-screen webcam: "reframe": "face".
   Gameplay with a webcam box: "reframe": "stack", "facecam": {"x","y","w","h"} and a "game" box around the action
   (pixels of 1920x1080).
4. Write picks.json: [{"id","start","end" (VOD times like 1:02:03.5),"hook" (3 to 7 words, true to the clip; tease the
   payoff without giving it away, like "Watch what his team does in this 1v2", not "His teammates were demonic"),"reframe",
   "facecam","game","caption" (one short line, no hashtags, ending in a question viewers will want to answer,
   like "Was this his teammates' fault or his?"; name the streamer and the game in the words so TikTok search finds it; only if a campaign requires a tag, add just that tag),"rage"}].
   "rage" ONLY when he is really mad and screaming (at a teammate, an enemy, the game), never just loud or hyped:
   [[from, to], ...] VOD times, one span per rage, from his first scream to when he stops raging (2 to 12 s each).
   Find them in work/screams.txt (loud AND far above his usual pitch, biggest first). Reject a line when the words
   show music, a video or commentator he is watching, singing, or happy hype. Most clips get no rage at all.
   During a span: red webcam, glowing eyes, laser beams toward the camera, punch-in on his loudest words, and his
   voice pitched down, bass-heavy, distorted and louder. No sound effects. Rage clips keep wordless pauses (no tighten).
   Optional "cut": [[from, to], ...] VOD times to drop inside a clip, e.g. while he is out of the webcam.
   Optional "style": {"accent": "#hex" (caption highlight color), "uppercase": true/false, "caption_y": 1230 (pixels
   from the top), "hook": false (no hook box)} to change one clip's look; zoom, punch and tighten also pass through.
   "tighten": false for a clip whose payoff is wordless gameplay (a fight, a clutch): tightening drops every
   stretch without words, so the play itself would be cut out. With it the whole clip is kept (minus "cut" ranges):
   use "cut" to drop slow stretches between kills, and "snap": false so start and end stay exactly where you set them.
5. `clipvod.py cut <dir> picks.json` in the background. Look at final/contact.jpg and fix bad crops, then send every
   final/clip-*.mp4 to the user with SendUserFile, with the hooks and captions from final/captions.txt.
6. Post right away without asking: the user wants every clip posted automatically. Upload each final straight to Buffer (no GitHub):
   upload_asset with file {name, size in bytes}, then `curl --fail-with-body -X PUT --data-binary "@<file>" "<upload.url>"`
   (the user approved these uploads); if the asset isn't "ready", check list_assets until it is. With the Buffer tools
   (list_channels for the IDs), create_post with mode shareNow (post as soon as each clip is made) on every channel, but TikTok posts at least 1 hour apart (customScheduled; posting several at once got them blocked as spam), assets [{video: {id}}]: TikTok text = caption;
   YouTube metadata.youtube = {type "short", title (hook + emoji, no hashtags), categoryId "20"}.
   Tell the user each post's time in America/Chicago.
A download refused by the network proxy names its host: ask the user to allow that host.
