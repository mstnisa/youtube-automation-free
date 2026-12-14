# YouTube Automation

An automated video system that turns a single topic into a narrated, publish-ready YouTube video in about five minutes.
No editing, no recording, and no monthly software bills.

![Demo](docs/screenshots/demo.gif)

| | |
|---|---|
| **Type** | Workflow automation, content production |
| **Stack** | n8n, Docker, Python (FastAPI), FFmpeg, edge-tts, Pollinations.ai, YouTube Data API |
| **Input** | One topic, typed into a single settings box |
| **Output** | A finished 30-second HD video with voiceover, title and description, published on YouTube |
| **Time per video** | About 5 minutes, with nobody watching it |
| **Running cost** | $0 a month |
| **Languages** | English, Bangla and many others |
| **Live example** | https://youtu.be/nW_8_EnA4jo |
| **Case study** | https://awalunnisa.com/projects/youtube-automation/ |

---

## Overview

Short videos are one of the cheapest ways for a brand, a teacher, a travel page or a news channel to reach new people.
The hard part is not the idea. It is the routine work behind every single video: writing a script, recording a voice,
finding pictures, editing them together, writing the title and description, then uploading.
Done by hand, that is two to three hours per video, every time.

Most businesses either stop posting after a few weeks, or pay an editor and a stack of monthly AI subscriptions to keep up.
I built this system to remove that routine work completely.
The person running the channel only decides what the video is about. The system does everything else and publishes it.

## What I built

An automated video pipeline in **n8n**, backed by a small media service I wrote in **Python** and packaged with **Docker**.
n8n controls the order of the steps and the hand-offs between them.
The media service does the heavy lifting: generating the voice, creating the images, adding camera movement,
and rendering the final video with **FFmpeg**.

## Tool choices

I chose free, reliable tools for every step on purpose, so the system costs nothing to run and is not tied to any paid plan.

| Task | Used here (free) | Premium option it can be swapped for |
|---|---|---|
| Script, title, description | Pollinations.ai text model | OpenAI, Gemini |
| Scene images | Pollinations.ai image model | OpenAI image, Midjourney |
| Voiceover | edge-tts neural voices | ElevenLabs |
| Camera movement | FFmpeg zoom and pan | Kling, Runway |
| Final render | FFmpeg | fal.ai |
| Final review | FFmpeg file checks + Pollinations.ai text model | A vision model that checks the real frames |
| Publishing | YouTube Data API | (same) |

Swapping one piece for a premium service leaves the rest of the workflow unchanged.

## Key results

- **From hours to minutes:** a video that takes two to three hours by hand is ready and published in about five minutes.
- **No editing skills needed:** the person running the channel only picks the topic.
- **Nothing goes out unchecked:** the title, description, narration and finished video are reviewed together before every upload.
- **No monthly bills:** the whole pipeline runs on free tools.
- **Consistent output:** every video follows the same length, format and quality.
- **Easy to change:** language, voice and video length are settings, not code.

## Walkthrough

Below is a real run of the system, from the topic to the published video. Every screenshot is from that same run.

```
Topic → Script → Voiceover → Scene images → Motion clips → Render → Final review → YouTube
```

### 1. Workflow overview

This is the whole system as it appears in n8n. Each box is one step, and the run moves from left to right.
The loop at the bottom is a status check: rendering takes a few minutes, so the workflow starts the render in the background,
waits one minute, checks whether the video is ready, and repeats until it is.
This keeps the system stable even when a video takes longer than expected.

![Workflow](docs/screenshots/01-workflow.jpg)

### 2. Input

Everything starts from one settings box. Here the topic is "Cox's Bazar, the longest sea beach in the world".
The same box also sets the language, the voice and the number of scenes.
Switching the language to Bangla and the voice to a Bangla voice produces a Bangla video with no other changes.
This box can just as easily be filled from a Google Sheet, a form or a content calendar.

![Input](docs/screenshots/02-input-topic.png)

### 3. Script generation

The topic goes to a language model with clear instructions.
It returns a YouTube title, a description with hashtags, and five short scenes.
Each scene has two parts: one sentence for the narrator to read, and a detailed picture description for that moment.
Keeping each scene short makes the final video about 30 seconds, which suits YouTube Shorts and social media.

![Script output](docs/screenshots/03-script-output.png)

### 4. Voiceover

The narration lines are joined into one script and turned into speech with a natural neural voice.
The system then measures how long the voice actually takes and splits that time across the scenes,
based on how many words each one has.
That is why every picture stays on screen for exactly as long as the narrator is talking about it, with no manual timing.

![Voice](docs/screenshots/06-voice-wave.png)

### 5. Scene images

Each picture description from the script is sent to an image model, which returns a 1280x720 HD image.
Because every description was written for its own line of narration, the pictures follow the story:
the shoreline first, then the waves, the fishing boats, the people on the beach, and the sunset at the end.

![Scene images](docs/screenshots/04-scene-images.jpg)

### 6. Motion clips

A slideshow of still pictures looks cheap.
So each image gets a slow camera movement, a zoom in, a zoom out or a pan, the same effect documentary editors use.
The movement changes from scene to scene so the video doesn't feel repetitive.
The three frames below are from one clip: the camera slowly moves in toward the shoreline.

![Zoom frames](docs/screenshots/05-zoom-frames.jpg)

### 7. Rendering

The clips are joined in order and the voiceover is laid on top, producing one MP4 file in HD.
The screenshot shows the full run as finished in n8n: every step green, done in about five minutes.

![Run completed](docs/screenshots/07-run-succeeded.png)

### 8. Final review

Each step can be right on its own and still not match the others.
The title might promise five facts while the narration covers three,
the description might drift to a different angle, or one picture might not fit the line spoken over it.
So before anything is published, one checkpoint looks at everything together.

First, the finished file itself is checked: it has sound, it is full HD,
every scene's clip is in it, and the narration is not cut off at the end.
Then a model reads the title, the description, every narration line and every picture brief side by side,
and only flags real mismatches, not style preferences.
One frame from the middle of each scene of the final video is also saved, so a person can see at a glance what was rendered.
With a free Pollinations key and a vision model set in `REVIEW_VISION_MODEL`, the model checks those real frames instead of the picture briefs.

If everything lines up, the video moves on to YouTube.
If not, the run stops before uploading, lists exactly what doesn't match, and keeps the video on the server for a person to look at.
The result is also saved as `review.json` next to the video.

### 9. Publishing

The last step uploads the video to YouTube through the official API,
using the title and description written in step 3, with the category and region already set.
YouTube returns the new video's ID, which confirms the upload.
The channel owner signs in with Google once, and no password is stored in the workflow.

![YouTube upload](docs/screenshots/08-youtube-upload-node.png)

### 10. Result

The video is live on the channel with its title and description, ready to be watched and shared.
From typing the topic to this page took about five minutes, and no one touched it in between.

![Video on YouTube](docs/screenshots/09-video-on-youtube.png)

## Where it can go next

The same pipeline can be extended in a few directions:

- **Daily posting on autopilot:** a schedule picks the next topic from a Google Sheet and publishes every morning.
- **Branding:** a logo, colours, intro and background music on every video.
- **More platforms:** vertical versions for YouTube Shorts, TikTok, Instagram Reels and Facebook.
- **Subtitles:** captions burned into the video for people who watch without sound.
- **Approval step:** when the final review flags something, the draft and the list of issues are sent on email or Telegram, and it goes live only after a person approves it.
- **Premium quality:** swap in premium voice or video models when the budget allows.

## Roadmap

- Subtitles burned into the video
- Background music and branding
- A daily schedule trigger with a Google Sheet of topics
- Vertical 9:16 output for Shorts and Reels

---

## Tech stack

- **n8n** for the workflow
- **Docker** to run everything
- **Python + FastAPI** for a small media service (voice, images, clips, merging)
- **FFmpeg** for all video work
- **edge-tts** for the voice
- **Pollinations.ai** for text and images
- **Cloudflare Tunnel** (free) so an online n8n can reach the media service on my computer

## Project structure

```
media-service/              Python service that makes voice, images and video
  app.py
  Dockerfile
  requirements.txt
docker-compose.yml          n8n + media service + free tunnel
docker-compose.server.yml   media service only, for a server that already runs n8n
workflow.json               the n8n workflow (import this)
docs/screenshots/           images used in this README
sample-video.mp4            a video made by this workflow
```

## Run it yourself

1. Install Docker Desktop.
2. Copy `.env.example` to `.env` and put any long random text in `MEDIA_TOKEN`.
3. Start everything:

   ```bash
   docker compose up -d --build
   ```

4. Open http://localhost:5678, go to **Workflows → Import from file**, and pick `workflow.json`.
5. In the **Video Settings** node, set `media_token` to the same value as in `.env`.
6. Click **Execute workflow**. The video is saved in `output/<job-id>/final.mp4`.

### Using an online n8n instead

If your n8n runs online, it needs a public link to reach the media service on your computer.
The `tunnel` service gives you one for free:

```bash
docker compose logs tunnel | grep trycloudflare.com
```

Put that link in `media_url` in the **Video Settings** node. Keep your computer and Docker running while the workflow runs.

### Faster runs

The free Pollinations tier makes one image at a time, so a run takes about 5 minutes.
A free key from https://enter.pollinations.ai makes it faster. Put it in `.env` as `POLLINATIONS_API_KEY`.
With a key you can also set `REVIEW_VISION_MODEL` so the final review looks at real frames from the video.

### Changing the video

In the **Video Settings** node:

- `topic`: what the video is about
- `language`: script language, for example `Bengali`
- `voice`: for example `en-US-GuyNeural`, `en-US-JennyNeural`, `bn-BD-NabanitaNeural`, `bn-BD-PradeepNeural`
- `scenes`: how many pictures/clips (default 5)

### YouTube upload setup

1. In Google Cloud Console, create a project and enable **YouTube Data API v3**.
2. Create an **OAuth client ID** (Web application). Use the redirect URL that n8n shows in its YouTube credential window.
3. In n8n, add a **YouTube OAuth2 API** credential with that client ID and secret, then sign in with Google.
4. Pick that credential in the **Upload to YouTube** node. Videos go up as `public`. Change Privacy Status there if you want them private.
