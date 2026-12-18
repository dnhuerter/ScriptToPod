# Roadmap

Status: December 2026. Order reflects priority.

## Done
- Script editor: import DOCX/MD/TXT/HTML, page view, outline, comments, folders, word count, running time.
- Recordings panel: folder browser, projects, waveform overview, chapters, markers, transcript with playback.
- Local transcription with Whisper, single file or a whole folder as an overnight queue.
- Search what was said across all transcripts of a folder.
- Live selection on the waveform, resizable split view, breadcrumbs back to every folder.
- Clips in the script: drag passages or whole files in, play, cut words, adjust both edges of a cut with preview.
- Rough cut for the audio editor: AAF with embedded recordings, one WAV per track, a mix WAV and a
  cut list. Checks for passages used twice, duplicate recordings and drift.

## Next
1. **Smoother clips.** Writing around clips must feel effortless: caret before and after a clip,
   Enter, Backspace, new paragraphs, selecting across clips.
2. **Field test with a real episode.** Make one possible podcast end to end: script, recordings,
   local transcription, clips, listening, export. Note everything that gets in the way.
3. **Speaker names.** Group voices automatically after transcription and name them from file
   metadata, the script's roles (`MOD:`, `Host:` …) and the conversation ("I'm …", "Thanks, …").
   Names show in clips and are easy to correct.
4. **Semantic search.** Find a moment by what it means, not only by its words, also across
   languages.
5. **Writing like in Word.** Clean page and line breaks for long scripts, and word-processor
   behaviour that feels natural: paragraphs, lists, tabs, page view, keyboard habits.
6. **Import from public media links.** Paste a link, get the audio and its transcript.
7. **Clean rewrite of the clip and audio code.** Rebuild clips, playback and cut editing from a
   written behaviour spec, with tests before and after, so nothing gets lost.

## Later
- **AI voice for host lines.** Speak missing lines locally with Qwen3-TTS (Apache-2.0), cached,
  always labelled as an AI voice. Optional download package.
- Automatic loudness levelling.
- Two monitors: detach the recordings browser into its own window, so recordings sit on one
  screen and the script on the other (both stay in sync: drag clips across, playhead, selection).
- Projects on disk: a project is a real folder with scripts, recordings, sounds and exports.
- Script cues: link `[SFX: …]` or `[Music: …]` to sounds automatically.
- Suggesting mode for script feedback.
- Matching script quotes against existing recordings.
- Cloud folders (Google Drive, Dropbox) last.
