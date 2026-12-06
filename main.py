"""A small Windows voice assistant for common, explicit desktop tasks."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import json
import tkinter as tk
from tkinter import ttk
import urllib.request
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext

try:
    import speech_recognition as sr
    import pyttsx3
    import pyaudio
    import sounddevice as sd
    import soundfile as sf
except ImportError as exc:
    raise SystemExit("Dependencies missing. Run: python -m pip install -r requirements.txt") from exc


class VoiceAssistant:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Everyday Voice Assistant")
        self.root.geometry("720x560")
        self.root.minsize(520, 480)
        self.recognizer = sr.Recognizer()
        self.tts = pyttsx3.init()
        self.tts.setProperty("rate", 175)
        self.audio = pyaudio.PyAudio()
        self.busy = False
        self.history: list[dict[str, str]] = []

        tk.Label(root, text="Everyday Assistant", font=("Segoe UI", 20, "bold")).pack(pady=(18, 4))
        tk.Label(root, text="Talk naturally. Local Ollama model replies and helps with approved desktop tasks.",
                 font=("Segoe UI", 10)).pack(pady=(0, 12))
        model_row = tk.Frame(root)
        model_row.pack(fill="x", padx=18)
        tk.Label(model_row, text="Ollama model:").pack(side="left")
        self.model_name = tk.Entry(model_row)
        self.model_name.insert(0, os.getenv("ASSISTANT_MODEL", "gpt-oss:20b-64k"))
        self.model_name.pack(side="left", fill="x", expand=True, padx=8)
        devices = tk.Frame(root)
        devices.pack(fill="x", padx=18, pady=(8, 2))
        tk.Label(devices, text="Microphone:").grid(row=0, column=0, sticky="w")
        tk.Label(devices, text="Speaker:").grid(row=1, column=0, sticky="w")
        self.input_devices = self._list_devices(input=True)
        self.output_devices = self._list_devices(input=False)
        self.input_choice = ttk.Combobox(devices, state="readonly", values=[d[0] for d in self.input_devices])
        self.output_choice = ttk.Combobox(devices, state="readonly", values=[d[0] for d in self.output_devices])
        self.input_choice.grid(row=0, column=1, sticky="ew", padx=8, pady=2)
        self.output_choice.grid(row=1, column=1, sticky="ew", padx=8, pady=2)
        devices.grid_columnconfigure(1, weight=1)
        if self.input_devices:
            self.input_choice.current(0)
        if self.output_devices:
            self.output_choice.current(0)
        self.log = scrolledtext.ScrolledText(root, state="disabled", wrap="word", font=("Segoe UI", 10), height=12)
        self.log.pack(fill="both", expand=True, padx=18, pady=8)
        row = tk.Frame(root)
        row.pack(fill="x", padx=18, pady=(8, 4))
        self.listen_button = tk.Button(row, text="🎙 Listen", command=self.listen, width=16, height=2)
        self.listen_button.pack(side="left")
        tk.Button(row, text="Type a command", command=self.type_command, height=2).pack(side="left", padx=8)
        tk.Button(row, text="Help", command=lambda: self.say(self.help_text()), height=2).pack(side="right")
        self.say("Hi! Use Listen to talk, or Type a command. Say help for examples.")

    def log_line(self, who: str, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", f"{who}: {text}\n\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def say(self, text: str) -> None:
        self.log_line("Assistant", text)
        threading.Thread(target=self._speak, args=(text,), daemon=True).start()

    def _list_devices(self, input: bool) -> list[tuple[str, int]]:
        devices = []
        for index in range(self.audio.get_device_count()):
            info = self.audio.get_device_info_by_index(index)
            channels = info.get("maxInputChannels" if input else "maxOutputChannels", 0)
            if channels:
                devices.append((f"{info['name']} (device {index})", index))
        return devices

    def _speak(self, text: str) -> None:
        import tempfile
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp:
                wav_path = temp.name
            self.tts.save_to_file(text, wav_path)
            self.tts.runAndWait()
            audio_data, sample_rate = sf.read(wav_path, dtype="float32")
            selected = self.output_choice.current()
            device_index = self.output_devices[selected][1] if selected >= 0 else None
            sd.play(audio_data, sample_rate, device=device_index)
            sd.wait()
        except Exception as exc:
            self.root.after(0, lambda error=str(exc): self.log_line("Audio", f"Speech output error: {error}"))
        finally:
            if "wav_path" in locals():
                Path(wav_path).unlink(missing_ok=True)

    def listen(self) -> None:
        if self.busy:
            return
        self.busy = True
        self.listen_button.configure(state="disabled", text="Listening…")
        threading.Thread(target=self._listen_worker, daemon=True).start()

    def _listen_worker(self) -> None:
        try:
            selected = self.input_choice.current()
            device_index = self.input_devices[selected][1] if selected >= 0 else None
            with sr.Microphone(device_index=device_index) as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = self.recognizer.listen(source, timeout=6, phrase_time_limit=12)
            command = self.recognizer.recognize_google(audio)
            self.root.after(0, lambda: self.handle(command))
        except sr.WaitTimeoutError:
            self.root.after(0, lambda: self.say("I didn't hear anything. Try again."))
        except sr.UnknownValueError:
            self.root.after(0, lambda: self.say("Sorry, I couldn't understand that. Please try again."))
        except Exception as exc:
            self.root.after(0, lambda error=str(exc): self.say(f"I couldn't access the microphone: {error}"))
        finally:
            self.root.after(0, self._listen_done)

    def _listen_done(self) -> None:
        self.busy = False
        self.listen_button.configure(state="normal", text="🎙 Listen")

    def type_command(self) -> None:
        from tkinter.simpledialog import askstring
        command = askstring("Type a command", "What would you like me to do?")
        if command:
            self.handle(command)

    @staticmethod
    def help_text() -> str:
        return ("Try: open Notepad; open Calculator; open Downloads; copy a folder; "
                "download a file. For copy and download, I'll ask for the paths and confirm first.")

    def handle(self, command: str) -> None:
        command = command.strip()
        self.log_line("You", command)
        normalized = command.lower().strip(" .!?\t")
        sites = {"youtube": "https://www.youtube.com", "google": "https://www.google.com",
                 "gmail": "https://mail.google.com", "wikipedia": "https://www.wikipedia.org",
                 "github": "https://github.com"}
        match = re.fullmatch(r"(?:please\s+)?(?:open|go to|launch)\s+(?:the\s+)?([a-z ]+?)(?:\s+on chrome)?", normalized)
        if match:
            target = match.group(1).strip()
            if target in sites:
                self.open_website(sites[target], target)
                return
            aliases = {"notepad": "notepad", "calculator": "calculator", "calc": "calculator",
                       "file explorer": "explorer", "explorer": "explorer", "downloads": "downloads",
                       "documents": "documents", "desktop": "desktop"}
            if target in aliases:
                self.open_target(aliases[target])
                return
        if re.fullmatch(r"(?:please\s+)?copy\s+(?:a\s+)?folder", normalized):
            self.copy_folder()
            return
        if re.fullmatch(r"(?:please\s+)?download\s+(?:a\s+)?file", normalized):
            self.download_file()
            return
        model_name = self.model_name.get().strip()
        threading.Thread(target=self._chat_worker, args=(command, model_name), daemon=True).start()

    def _chat_worker(self, command: str, model_name: str) -> None:
        try:
            messages = [{"role": "system", "content": (
                "You are a friendly voice assistant. Have natural, concise conversation. "
                "You may help with these desktop actions only: open Notepad, Calculator, File Explorer, "
                "Downloads, Documents, Desktop; copy a user-selected folder; download a user-provided HTTPS URL. "
                "You may also open youtube, google, gmail, wikipedia, or github in Chrome using "
                "[ACTION:website:youtube], [ACTION:website:google], [ACTION:website:gmail], "
                "[ACTION:website:wikipedia], or [ACTION:website:github]. "
                "When a user requests an action, reply with exactly one action marker on its own line: "
                "[ACTION:open:notepad], [ACTION:open:calculator], [ACTION:open:explorer], "
                "[ACTION:open:downloads], [ACTION:open:documents], [ACTION:open:desktop], "
                "[ACTION:copy_folder], or [ACTION:download]. Explain the action briefly too. "
                "Never claim an action is complete before it runs. Do not invent commands or run arbitrary code. "
                "For unsupported tasks, say so and offer available actions."
            )}]
            messages.extend(self.history[-4:])
            messages.append({"role": "user", "content": command})
            payload = json.dumps({"model": model_name, "messages": messages,
                                  "stream": False, "keep_alive": "30m",
                                  "options": {"num_predict": 120}}).encode()
            req = urllib.request.Request("http://localhost:11434/api/chat", data=payload,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as response:
                answer = json.loads(response.read()).get("message", {}).get("content", "").strip()
            self.history.extend([{"role": "user", "content": command},
                                 {"role": "assistant", "content": answer}])
            self.root.after(0, lambda: self._process_answer(answer))
        except Exception as exc:
            self.root.after(0, lambda error=str(exc): self.say(
                f"I couldn't reach Ollama. Make sure it is running and the model name is installed. Details: {error}"))

    def _process_answer(self, answer: str) -> None:
        match = re.search(r"\[ACTION:(open|website|copy_folder|download)(?::([a-z_]+))?\]", answer)
        if match:
            answer = re.sub(r"\[ACTION:[^\]]+\]", "", answer).strip()
            if answer:
                self.say(answer)
            if match.group(1) == "open":
                targets = {"notepad", "calculator", "explorer", "downloads", "documents", "desktop"}
                target = match.group(2) or ""
                if target in targets:
                    self.open_target(target)
                else:
                    self.say("I didn't recognize that app action. Please try again.")
            elif match.group(1) == "website":
                sites = {"youtube": "https://www.youtube.com", "google": "https://www.google.com",
                         "gmail": "https://mail.google.com", "wikipedia": "https://www.wikipedia.org",
                         "github": "https://github.com"}
                site = match.group(2) or ""
                if site in sites:
                    self.open_website(sites[site], site)
                else:
                    self.say("I can open YouTube, Google, Gmail, Wikipedia, or GitHub in Chrome.")
            elif match.group(1) == "copy_folder":
                self.copy_folder()
            else:
                self.download_file()
        else:
            self.say(answer or "I didn't get a response. Try again.")

    def open_target(self, command: str) -> None:
        known = {
            "notepad": ["notepad.exe"], "calculator": ["calc.exe"],
            "file explorer": ["explorer.exe"], "explorer": ["explorer.exe"],
            "downloads": ["explorer.exe", str(Path.home() / "Downloads")],
            "documents": ["explorer.exe", str(Path.home() / "Documents")],
            "desktop": ["explorer.exe", str(Path.home() / "Desktop")],
        }
        target = next((name for name in known if name in command), None)
        if not target:
            self.say("For safety, I can open Notepad, Calculator, File Explorer, Downloads, Documents, or Desktop.")
            return
        try:
            subprocess.Popen(known[target], shell=False)
            self.say(f"Opening {target}.")
        except OSError as exc:
            self.say(f"I couldn't open {target}: {exc}")

    def open_website(self, url: str, name: str) -> None:
        chrome_paths = [
            Path(os.getenv("PROGRAMFILES", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe",
            Path(os.getenv("PROGRAMFILES(X86)", "C:/Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
            Path(os.getenv("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
        ]
        chrome = next((str(path) for path in chrome_paths if path.is_file()), None)
        try:
            if chrome:
                subprocess.Popen([chrome, url], shell=False)
            else:
                os.startfile(url)
            self.say(f"Opening {name} in Chrome." if chrome else f"Opening {name} in your default browser. Chrome wasn't found.")
        except OSError as exc:
            self.say(f"I couldn't open {name}: {exc}")

    def copy_folder(self) -> None:
        source = filedialog.askdirectory(title="Choose the folder to copy")
        if not source:
            self.say("Folder copy cancelled.")
            return
        destination = filedialog.askdirectory(title="Choose where to copy it")
        if not destination:
            self.say("Folder copy cancelled.")
            return
        src, dst = Path(source).resolve(), Path(destination).resolve()
        target = dst / src.name
        if src == dst or src in dst.parents or target.exists():
            self.say("That destination could overwrite or copy into the source folder, so I stopped.")
            return
        if messagebox.askyesno("Confirm folder copy", f"Copy this folder?\n\n{src}\n\nto\n\n{target}"):
            try:
                shutil.copytree(src, target)
                self.say(f"Folder copied to {target}.")
            except OSError as exc:
                self.say(f"Copy failed: {exc}")
        else:
            self.say("Folder copy cancelled.")

    def download_file(self) -> None:
        from tkinter.simpledialog import askstring
        url = askstring("Download a file", "Paste the file URL (https://…):")
        if not url:
            self.say("Download cancelled.")
            return
        if not url.lower().startswith("https://"):
            self.say("For safety, downloads must use an HTTPS URL.")
            return
        name = Path(url.split("?", 1)[0]).name or "download"
        destination = filedialog.asksaveasfilename(title="Save downloaded file as", initialfile=name)
        if not destination:
            self.say("Download cancelled.")
            return
        if not messagebox.askyesno("Confirm download", f"Download from:\n{url}\n\nSave to:\n{destination}"):
            self.say("Download cancelled.")
            return
        self.say("Starting the download.")
        threading.Thread(target=self._download_worker, args=(url, destination), daemon=True).start()

    def _download_worker(self, url: str, destination: str) -> None:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "EverydayVoiceAssistant/1.0"})
            with urllib.request.urlopen(request, timeout=30) as response, open(destination, "wb") as output:
                shutil.copyfileobj(response, output)
            self.root.after(0, lambda: self.say(f"Download finished: {destination}"))
        except Exception as exc:
            self.root.after(0, lambda error=str(exc): self.say(f"Download failed: {error}"))


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("This starter currently supports Windows only.")
    root = tk.Tk()
    VoiceAssistant(root)
    root.mainloop()
