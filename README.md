# ScriptToPod

**Turn a script into a podcast you can listen to, before you ever go into the studio.**

ScriptToPod is a small, local, text-first audio editor. Write or import your script, pull
passages from your raw recordings into it as playable clips, and listen to the episode as a
rough cut. It edits audio by editing text, in the spirit of tools like Descript, but it is
deliberately light: one window, your files stay on your disk, and transcription runs on your
own machine.

![A script with audio clips, next to the transcript of an interview](docs/4-transcript.png)

Try it with the fictional example episode in [`examples/demo`](examples/demo/README.md).

## Who it is for

Podcast and radio makers who start from a script. A typical episode has a host's lines and
original sound (interviews, field recordings, sound effects). ScriptToPod lets you place that
sound right inside the script, hear how it flows, and fix the order and the cuts in text,
long before the real mix.

## What it can do today

**Script editor**
- Import `.docx`, `.md`, `.txt` and `.html`. Headings, bold and lists are kept.
- Page view like a word processor, with outline, comments, folders, word count and an
  estimated running time (150 words per minute).
- A collapsible formatting bar (⌥⌘F) and export as `.html` (opens in Word) or `.txt`.

**Recordings**
- A recordings panel slides in on the right at half the screen (⌘J, or hover the right edge).
- Browse any folder of audio. Pin folders as projects.
- Each recording shows an overview waveform, chapters, markers (press M) and the transcript
  with the word that is playing highlighted. Click a word to jump, drag on the waveform to scrub.
- Passages already used in the script are marked in the transcript and on the waveform.

**Transcription (local)**
- Local Whisper with word timestamps. Nothing is uploaded.
- Transcribe a single file or a **whole folder overnight** as a queue (the Mac stays awake while it runs).
- **Search what was said** across every transcript in a folder. Click a hit to jump there.

**Audio clips in the script**
- Select words in a transcript and drag them into the script. They become a clip ("pill").
- Drag a whole audio file (a gong, a music bed) into the script as a clip.
- Space plays the clip you are on. Select words inside a clip and press Backspace to cut them.
- Open a cut to adjust both edges with a waveform, scrubbing and a ▶ Preview of the transition.

## A quick tour

All pictures show the fictional example episode from [`examples/demo`](examples/demo/README.md).
Most of the time you work with both side panels closed: just the page.

| | |
| --- | --- |
| ![Script editor](docs/1-script.png) **Start on a clean page.** Write or import a script; clips sit right between the lines. | ![Recordings](docs/2-recordings.png) **Open the recordings panel** on the right (⌘J). |
| ![Folder](docs/3-folder.png) **Browse a folder** and transcribe it locally, one file or all at once. | ![Transcript](docs/4-transcript.png) **Select words** in a transcript. The waveform shows the selection live. |
| ![Drag into the script](docs/5-drag-into-script.png) **Drag the selection into the script.** It becomes a playable clip. | ![Stretch a clip](docs/6-stretch-clip.png) **Pull a clip's handles** to open it wider or tighter, with the waveform to guide you. |
| ![Search](docs/7-search.png) **Search what was said** across every transcript in a folder. | ![Scripts](docs/8-scripts.png) **Your scripts and their outline** live in the left panel (⌘\\). |

## Where it is going: a rough cut for the audio editor

The idea behind ScriptToPod is that the editorial team does the first cut in text. Once the
script and its clips are in place, you will be able to **export everything as AAF** and hand it
to the audio editor. They open it in their DAW and start from a rough cut in which every
passage is already placed and trimmed, instead of from a folder of raw files.
*AAF export is planned, not built yet (see the roadmap).*

Search will become **semantic**: ask for "the moment he talks about being afraid" and find it,
even if those words were never said, across languages too. *Today the search matches the words
that were said; semantic search is planned.*

## What it cannot do yet

Be aware of these gaps before you rely on it:

- **No audio export yet.** You can listen to the rough cut in the app, but you cannot render it
  to a WAV or hand it to a DAW yet.
- **No AI voice yet.** Missing host lines are not spoken yet (planned: local Qwen3-TTS, clearly
  labelled as an AI voice).
- **Speaker names are not automatic yet.** Speakers appear as "Speaker 1 / 2" when the transcript
  has them. Name detection from metadata, the script and the conversation is in development.
- No semantic search yet (search matches the words that were said).
- macOS first. The folder picker and "stay awake" use macOS tools. Other systems may work but are untested.
- Scripts are stored in a local `data/` folder of the app, not yet as project folders.

## Getting started

You need macOS, Python 3.10+ and Node.js (only to build the app once).

1. Double-click **`Setup ScriptToPod.command`**. It builds the app, creates `.venv` with
   Whisper and downloads the `small` model into `models/`. Add `--speakers` in Terminal to also
   install the optional speaker-detection packages.
2. Double-click **`Start ScriptToPod.command`** and keep the window open.
   The app opens at <http://127.0.0.1:8790>.

Already have Whisper installed somewhere else? Create `data/config.json`:

```json
{
  "whisperPython": "~/path/to/venv/bin/python",
  "whisperModels": "~/path/to/whisper-models",
  "roots": ["~/Music/Recordings"]
}
```

`roots` limits which folders the app may browse (default: your home folder).


## How it works

| Part | What it is |
| --- | --- |
| `src/` | The app: TypeScript, Vite and Tiptap (ProseMirror). Builds to a single file `app/index.html`. |
| `server/scripttopod.py` | A small local server (Python standard library only) on `127.0.0.1:8790`. Serves the app and audio, computes waveforms, saves your scripts, runs the transcription queue. It only accepts requests from this machine. |
| `server/whisper_worker.py` | Runs Whisper for one file and writes the transcript into the app cache. |
| `server/speakers_worker.py` | Work in progress: groups voices and suggests names. |
| `tests/e2e.cjs` | End-to-end checks with Playwright. |

Transcripts next to a recording (`name.json` in Whisper's JSON format) are picked up automatically.

## Development

```sh
npm install
npm run dev      # app with hot reload (start the server too)
npm run build    # writes app/index.html
python3 server/scripttopod.py
```

## Roadmap

See [ROADMAP.md](ROADMAP.md) and what changed in [CHANGELOG.md](CHANGELOG.md). Next up: the AAF rough cut for the audio editor, speaker names and semantic search.

## License

No license has been chosen yet. All rights reserved.
