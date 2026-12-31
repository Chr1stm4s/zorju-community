# Third-party components

The MIT license in the repository root applies to Zorju project code. Dependencies, model weights, fonts and upstream libraries retain their own terms.

- Three.js and its geometry helpers are distributed under the [Three.js license](office/ui/Three-LICENSE.txt).
- Anuphan is distributed under the [SIL Open Font License](office/ui/Anuphan-OFL.txt).
- The [speech preparation script](scripts/speech.py) downloads the multilingual Whisper small conversion, Silero VAD and the 3D-Speaker CAMPPlus encoder from [sherpa-onnx ASR releases](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) and [speaker releases](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models). No speech weights, recordings or voice profiles are in Git.
- See [Python dependencies](office/requirements-win.txt), [optional utility packages](scripts/packages.txt), [WebView2](desktop/Zorju.csproj) and [Roslyn tooling](office/build-bridges.ps1) for exact dependency versions. Microsoft components and their redistributables retain Microsoft terms.
- Check each dependency and model's terms before redistributing builds. Ollama, local LLMs and third-party Windows applications are installed separately.
