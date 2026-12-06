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
import urllib.request
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext

try:
    import speech_recognition as sr
    import pyttsx3
except ImportError as exc:
    raise SystemExit("Dependencies missing. Run: python -m pip install -r requirements.txt") from exc


class VoiceAssistant:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Everyday Voice Assistant")
        self.root.geometry("720x560")
        self.root.minsize(520, 420)
        self.recognizer = sr.Recognizer()
        self.tts = pyttsx3.init()
        self.tts.setProperty("rate", 175)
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
        self.log = scrolledtext.ScrolledText(root, state="disabled", wrap="word", font=("Segoe UI", 10))
        self.log.pack(fill="both", expand=True, padx=18, pady=8)
        row = tk.Frame(root)
        row.pack(fill="x", padx=18, pady=(8, 4))
        self.listen_button = tk.Button(row, text="🎙 Listen", command=self.listen, width=16, height=2)
        self.listen_button.pack(side="left")
        tk.Button(row, text="Type a command", command=self.type_command, height=2).pack(side="left", padx=8)
        tk.Button(row, text="Help", command=lambda: self.say(self.help_text()), height=2).pack(side="right")
        self.say("Hi! Click Listen and tell me what you would like me to do. Say help for examples.")

    def log_line(self, who: str, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", f"{who}: {text}\n\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def say(self, text: str) -> None:
        self.log_line("Assistant", text)
        threading.Thread(target=lambda: self.tts.say(text) or self.tts.runAndWait(), daemon=True).start()

    def listen(self) -> None:
        if self.busy:
            return
        self.busy = True
        self.listen_button.configure(state="disabled", text="Listening…")
        threading.Thread(target=self._listen_worker, daemon=True).start()

    def _listen_worker(self) -> None:
        try:
            with sr.Microphone() as source:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = self.recognizer.listen(source, timeout=6, phrase_time_limit=12)
            command = self.recognizer.recognize_sphinx(audio)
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
        threading.Thread(target=self._chat_worker, args=(command,), daemon=True).start()

    def _chat_worker(self, command: str) -> None:
        try:
            messages = [{"role": "system", "content": (
                "You are a friendly voice assistant. Have natural, concise conversation. "
                "You may help with these desktop actions only: open Notepad, Calculator, File Explorer, "
                "Downloads, Documents, Desktop; copy a user-selected folder; download a user-provided HTTPS URL. "
                "When a user requests an action, reply with exactly one action marker on its own line: "
                "[ACTION:open:notepad], [ACTION:open:calculator], [ACTION:open:explorer], "
                "[ACTION:open:downloads], [ACTION:open:documents], [ACTION:open:desktop], "
                "[ACTION:copy_folder], or [ACTION:download]. Explain the action briefly too. "
                "Never claim an action is complete before it runs. Do not invent commands or run arbitrary code. "
                "For unsupported tasks, say so and offer available actions."
            )}]
            messages.extend(self.history[-10:])
            messages.append({"role": "user", "content": command})
            payload = json.dumps({"model": self.model_name.get().strip(), "messages": messages,
                                  "stream": False}).encode()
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
        match = re.search(r"\[ACTION:(open|copy_folder|download)(?::([a-z_]+))?\]", answer)
        if match:
            answer = re.sub(r"\[ACTION:[^\]]+\]", "", answer).strip()
            self.say(answer or "I can do that. Please confirm the details.")
            if match.group(1) == "open":
                self.open_target(match.group(2) or "")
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
