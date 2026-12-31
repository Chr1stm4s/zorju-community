# Third-party components

The MIT license in the repository root applies to Zorju project code. Dependencies, model weights, fonts and upstream libraries retain their own terms.

- Three.js and its geometry helpers are distributed under the [Three.js license](office/ui/Three-LICENSE.txt).
- Anuphan is distributed under the [SIL Open Font License](office/ui/Anuphan-OFL.txt).
- The [speech preparation script](office/speech_assets.py) downloads the multilingual Whisper small conversion, Silero VAD and the 3D-Speaker CAMPPlus encoder from [sherpa-onnx ASR releases](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models) and [speaker releases](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models). No speech weights, recordings or voice profiles are in Git.
- See [Python dependencies](office/requirements-win.txt), [optional utility packages](scripts/packages.txt), [WebView2](desktop/Zorju.csproj) and [Roslyn tooling](office/build-bridges.ps1) for exact dependency versions. Microsoft components and their redistributables retain Microsoft terms.
- The Windows installer includes a self-contained .NET desktop build, a Python runtime and dependency notices in `Notices.txt`. The optional [WebView2 bootstrapper](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution) is obtained separately from Microsoft when needed.
- If you select a model that needs [Ollama for Windows](https://docs.ollama.com/windows), Zorju offers to download the official [Ollama installer](https://github.com/ollama/ollama/releases/tag/v0.40.26). The [Qwen 3.5 model weights](https://ollama.com/library/qwen3.5) are obtained separately using [Ollama pull](https://docs.ollama.com/api/pull). Review the model license on the tag you select.
- Check each dependency and model's terms before redistributing builds. Ollama, local LLMs and third-party Windows applications are installed separately.
