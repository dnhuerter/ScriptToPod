# Roadmap

Status: December 2026. Order reflects priority.

## Done
- Script editor: import DOCX/MD/TXT/HTML, page view, outline, comments, folders, word count, running time.
- Recordings panel: folder browser, projects, waveform overview, chapters, markers, transcript with playback.
- Local transcription with Whisper, single file or a whole folder as an overnight queue.
- Search what was said across all transcripts of a folder.
- Clips in the script: drag passages or whole files in, play, cut words, adjust both edges of a cut with preview.

## Next
1. **Speaker names.** Group voices automatically after transcription and name them from file
   metadata, the script's roles (`MOD:`, `Host:` …) and the conversation ("I'm …", "Thanks, …").
   Names show in clips and are easy to correct.
2. **AI voice for host lines.** Speak missing lines locally with Qwen3-TTS (Apache-2.0), cached,
   always labelled as an AI voice. Optional download package.
3. **Audio export.** Render the rough cut to WAV, and export it as AAF so the audio editor
   starts in their DAW from a rough cut with every passage already placed and trimmed.
4. **Projects on disk.** A project is a real folder with scripts, recordings, sounds and exports.

## Later
- Semantic search (by meaning, also across languages).
- Import from public media links.
- Script cues: link `[SFX: …]` or `[Music: …]` to sounds automatically.
- Suggesting mode for script feedback.
- Automatic loudness levelling.
- Matching script quotes against existing recordings.
- Clean page and line breaks for long scripts, and word-processor behaviour that feels natural
  (like Word: paragraphs, lists, tabs, page view, keyboard habits).
- Two monitors: detach the recordings browser into its own window, so recordings sit on one
  screen and the script on the other (both stay in sync: drag clips across, playhead, selection).
- Cloud folders (Google Drive, Dropbox) last.
