# Reproducing model responses locally

The collector stores the prompt, model configuration and backend response before the evaluator extracts a DAX expression. Use Python 3.11 or later on Windows x64 with a Vulkan-capable GPU. Allow about 15 GB for the initial download and verification. The models load one at a time.

| Component | Pinned build |
| --- | --- |
| Qwen2.5-Coder-7B-Instruct | Q4_K_M from the Qwen GGUF release, revision `13fb94bfda8c8cf22497dc57b78f391a9acb426a` |
| Phi-4-mini-instruct | Bartowski Q4_K_M GGUF, revision `7ff82c2aaa4dde30121698a973765f39be5288c0` |
| llama.cpp | Vulkan build b8500, commit `342d6125bcda31f8bbda5df4a74afcf4b2d8c681` |

The manifest gives file sizes, download sources and SHA-256 digests. The collector checks both weights and runtime files before inference. [Inference manifest](../inference_manifest.json)

```powershell
$env:DAXLAB_LLM_HOME = Join-Path (Split-Path -Parent $PWD.Path) 'dax-llm-cache'
python lab.py prepare_inference
python lab.py inference initial-jobs --out runs/initial-jobs.json
python lab.py inference generate --jobs runs/initial-jobs.json --out runs/generations.json
```

Use `--asset runtime`, `--asset qwen-coder-7b` or `--asset phi4-mini` to prepare one component. For the later experiments use their own generation commands and list of jobs. The server listens on loopback and uses offline mode. Each job has an ID, task, model and prompt. The user message is the original Chinese business question; the common system instruction requests a single DAX expression.

Each generation uses a fresh chat, the pinned model's chat template, a context window of 8,192 tokens and up to 768 generated tokens. Temperature is zero, top-k is 1, top-p is 1, the repeat penalty is 1 and the seed is 42. Driver or hardware differences can change a fresh response.

The collector writes a record after each response. A rerun resumes unfinished jobs and checks their identities. `completed` means the model stopped naturally; `truncated` means it reached the token limit. Use `--retry-errors` for infrastructure failures. Failed attempts remain in `previous_attempts`. Incorrect DAX is scored as submitted. To reproduce the published scores, use the archived responses.
