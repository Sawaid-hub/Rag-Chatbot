# Everyday Voice Assistant

A local conversational voice assistant for everyday Windows tasks. It uses online Google speech recognition for microphone input, Windows voices for spoken replies, and a local model served by [Ollama](https://ollama.com/) to understand natural-language requests. Speech recognition needs an internet connection; conversation with Ollama stays on the local machine.

## Run it

1. Install and start Ollama.
2. Make sure the model you want is installed (`ollama list`). Set its exact name in the **Ollama model** field in the app.
3. Install Python dependencies and start the app:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   python main.py
   ```

The default model is `gpt-oss:20b-64k`, which was present in the Ollama model list when this starter was updated. Set `ASSISTANT_MODEL` to change the default, or edit the model field in the app. Qwen works through Ollama when its model has been downloaded there; it did not appear in the current `ollama list` check. If your Qwen download is a GGUF file, import it into Ollama using a Modelfile, then select the resulting Ollama model name in the app.

## Supported actions

- Open Notepad, Calculator, File Explorer, Downloads, Documents, or Desktop.
- Copy a folder after choosing source and destination and confirming.
- Download a file from an HTTPS URL after choosing a save location and confirming.

The model can converse naturally, but desktop actions are limited to these flows. The app also has a typed-command fallback. Model replies require the local Ollama service to be running.

