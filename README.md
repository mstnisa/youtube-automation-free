# YouTube Automation (Free)

An n8n workflow that turns a single topic into a narrated short video and publishes it to YouTube, with no manual editing and no paid services.

![Demo](docs/screenshots/demo.gif)

| | |
|---|---|
| **Type** | Workflow automation, content production |
| **Stack** | n8n, Docker, Python (FastAPI), FFmpeg, edge-tts, Pollinations.ai, YouTube Data API |
| **Input** | One topic, e.g. *"Cox's Bazar, the longest sea beach in the world"* |
| **Output** | A 30-second 1280x720 video with voiceover, title and description, live on YouTube |
| **Run time** | About 5 minutes per video |
| **Cost** | $0 |
| **Live example** | https://youtu.be/nW_8_EnA4jo |

---

## Overview

Publishing a short faceless video normally means doing the same chain of tasks by hand every time:
coming up with an idea, writing a script, recording a voiceover, finding visuals for each part,
editing everything together, then writing the title and description and uploading.
For one person, that is a few hours per video, which makes posting regularly difficult.

The tools that usually speed this up (OpenAI, ElevenLabs, Kling, fal.ai) each need a paid plan.
For a new creator or a small team that only wants to test an idea, that cost adds up before anything is published.

This project handles the whole chain in one n8n workflow.
The only manual step is typing the topic. Everything after that, from the script to the upload, runs on its own,
and every paid service is replaced with a free alternative.

## Tool choices

| Task | Common paid option | Used here (free) |
|---|---|---|
| Script, title, image prompts | OpenAI | Pollinations.ai text API |
| Scene images | OpenAI image | Pollinations.ai image API |
| Voiceover | ElevenLabs | edge-tts (Microsoft neural voices) |
| Image to video clip | Kling | FFmpeg zoom/pan effect |
| Merging clips and audio | fal.ai | FFmpeg |
| Publishing | YouTube Data API | YouTube Data API (free Google account) |

## Key results

- One click takes a topic to a published YouTube video
- About 5 minutes from start to upload, with no editing software
- Zero running cost
- Language, voice and number of scenes can be changed from a single settings node, including Bangla voices

## Walkthrough

### 1. Workflow overview

This is the full workflow in n8n. It runs from left to right.

![Workflow](docs/screenshots/01-workflow.jpg)

### 2. Input

All you change is the **Video Settings** node: the topic, the language, the voice, and how many scenes you want.

![Input](docs/screenshots/02-input-topic.png)

### 3. Script generation

The **Ideator** step asks the AI for a title, a description, and 5 short scenes.
Each scene has a line for the voiceover and a prompt for its picture.

![Script output](docs/screenshots/03-script-output.png)

### 4. Voiceover

The script is turned into speech with edge-tts. The length of the voice decides how long each scene stays on screen.

![Voice](docs/screenshots/06-voice-wave.png)

### 5. Scene images

The image prompts are sent to Pollinations.ai, which returns a 1280x720 picture for each scene.

![Scene images](docs/screenshots/04-scene-images.jpg)

### 6. Motion clips

A still picture looks boring in a video. FFmpeg adds a slow zoom or pan to each one, so it feels like camera movement.
Below are three frames from the same clip. The camera slowly moves in.

![Zoom frames](docs/screenshots/05-zoom-frames.jpg)

### 7. Rendering

The clips are put together in order and the voiceover is added on top. The result is one MP4 file.

Making the video takes a few minutes, so n8n doesn't sit and wait on one long request.
It starts the job, waits a minute, checks if the video is ready, and repeats until it is.

![Run succeeded](docs/screenshots/07-run-succeeded.png)

### 8. Publishing

The last step downloads the final video and uploads it to YouTube with the title and description from step 3.

![YouTube upload](docs/screenshots/08-youtube-upload-node.png)

### 9. Result

The video is live on the channel.

![Video on YouTube](docs/screenshots/09-video-on-youtube.png)

## Roadmap

- Subtitles burned into the video
- Background music
- A schedule trigger so a new video goes out every day
- A Google Sheet of topics, so it picks the next topic on its own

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
