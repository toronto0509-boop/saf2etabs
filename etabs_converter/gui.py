# -*- coding: utf-8 -*-
"""Simple one-window GUI for saf2etabs.

User workflow:
  1. Browse to their SAF .xlsx (it stays where it is).
  2. "Check SAF" previews counts and warnings without touching ETABS.
  3. "Convert to ETABS" runs the full pipeline and writes the .EDB next to
     the source SAF, then proves the saved file reloads.

No folders to move, no commands to type.
"""
from __future__ import annotations

import queue
import threading
from pathlib import Path
from typing import Optional

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

from . import config, pipeline


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("SAF → ETABS Converter")
        self.root.minsize(720, 520)

        self.saf_path: Optional[Path] = None
        self.out_path: Optional[Path] = None
        self.queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.busy = False

        self._build_ui()
        self.root.after(100, self._drain_queue)

    # -- layout ----------------------------------------------------------
    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}
        frm = ttk.Frame(self.root)
        frm.pack(fill=tk.BOTH, expand=True, padx=12, pady=12)

        # SAF row
        ttk.Label(frm, text="SAF workbook (.xlsx):").grid(
            row=0, column=0, sticky="w", **pad)
        self.saf_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.saf_var).grid(
            row=0, column=1, sticky="ew", **pad)
        ttk.Button(frm, text="Browse…", command=self._browse_saf).grid(
            row=0, column=2, **pad)

        # Output row
        ttk.Label(frm, text="Output model (.EDB):").grid(
            row=1, column=0, sticky="w", **pad)
        self.out_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.out_var).grid(
            row=1, column=1, sticky="ew", **pad)
        ttk.Button(frm, text="Save as…", command=self._browse_out).grid(
            row=1, column=2, **pad)

        # Optional shell row
        ttk.Label(frm, text="Base model (optional):").grid(
            row=2, column=0, sticky="w", **pad)
        self.shell_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.shell_var).grid(
            row=2, column=1, sticky="ew", **pad)
        ttk.Button(frm, text="Browse…", command=self._browse_shell).grid(
            row=2, column=2, **pad)

        # Actions
        actions = ttk.Frame(frm)
        actions.grid(row=3, column=0, columnspan=3, **pad)
        self.check_btn = ttk.Button(actions, text="Check SAF (preview)",
                                    command=self._on_check)
        self.check_btn.pack(side=tk.LEFT, padx=6)
        self.convert_btn = ttk.Button(actions, text="Convert to ETABS",
                                      command=self._on_convert)
        self.convert_btn.pack(side=tk.LEFT, padx=6)

        note = ("The .EDB is saved next to your SAF file. "
                "Supports, end releases and loads are not carried by the SAF "
                "and must be added in ETABS afterwards. "
                "Leave “Base model” empty to use the bundled 2-storey shell; "
                "for taller buildings pick a saved ETABS model with enough stories.")
        ttk.Label(frm, text=note, wraplength=680, foreground="#555555").grid(
            row=4, column=0, columnspan=3, sticky="w", **pad)

        # Log
        self.log = scrolledtext.ScrolledText(frm, height=18, wrap=tk.WORD,
                                             state=tk.DISABLED)
        self.log.grid(row=5, column=0, columnspan=3, sticky="nsew", **pad)
        frm.rowconfigure(5, weight=1)
        frm.columnconfigure(1, weight=1)

        # Status
        self.status = tk.StringVar(value="Ready.")
        ttk.Label(self.root, textvariable=self.status, anchor="w",
                  relief=tk.SUNKEN, padding=(8, 4)).pack(
            fill=tk.X, side=tk.BOTTOM)

    # -- file pickers ----------------------------------------------------
    def _browse_saf(self) -> None:
        path = filedialog.askopenfilename(
            title="Select the SAF workbook",
            filetypes=[("SAF Excel", "*.xlsx"), ("All files", "*.*")])
        if not path:
            return
        self.saf_path = Path(path)
        self.saf_var.set(str(self.saf_path))
        default_out = self.saf_path.with_name(self.saf_path.stem + "_ModelC.EDB")
        self.out_path = default_out
        self.out_var.set(str(default_out))
        self._log(f"Selected: {self.saf_path.name}")

    def _browse_out(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Save ETABS model as",
            defaultextension=".EDB",
            filetypes=[("ETABS model", "*.EDB")])
        if not path:
            return
        self.out_path = Path(path)
        self.out_var.set(str(self.out_path))

    def _browse_shell(self) -> None:
        path = filedialog.askopenfilename(
            title="Optional base model (.EDB)",
            filetypes=[("ETABS model", "*.EDB"), ("All files", "*.*")])
        if not path:
            return
        self.shell_var.set(path)

    # -- queue / logging -------------------------------------------------
    def _log(self, text: str) -> None:
        self.log.configure(state=tk.NORMAL)
        self.log.insert(tk.END, text + "\n")
        self.log.see(tk.END)
        self.log.configure(state=tk.DISABLED)

    def _drain_queue(self) -> None:
        while True:
            try:
                kind, payload = self.queue.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self._log(str(payload))
            elif kind == "status":
                self.status.set(str(payload))
            elif kind == "busy":
                self._set_busy(bool(payload))
            elif kind == "done":
                ok, msg = payload
                if ok:
                    messagebox.showinfo("Done", msg)
                else:
                    messagebox.showerror("Conversion failed", msg)
                self._set_busy(False)
            elif kind == "error":
                messagebox.showerror("Error", str(payload))
                self._set_busy(False)
        self.root.after(100, self._drain_queue)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = tk.DISABLED if busy else tk.NORMAL
        self.check_btn.configure(state=state)
        self.convert_btn.configure(state=state)

    # -- worker threads --------------------------------------------------
    def _require_saf(self) -> bool:
        if not self.saf_path or not self.saf_path.exists():
            messagebox.showwarning("Missing file", "Please select a SAF .xlsx first.")
            return False
        return True

    def _on_check(self) -> None:
        if self.busy or not self._require_saf():
            return
        self._set_busy(True)
        threading.Thread(target=self._check_worker, daemon=True).start()

    def _check_worker(self) -> None:
        try:
            self.queue.put(("status", "Reading SAF…"))
            model, report = pipeline.load_saf(self.saf_path)
            lines = [
                f"Joints: {len(model.joints)}",
                f"Frames: {len(model.frames)}  "
                f"(columns {sum(f.kind == 'column' for f in model.frames)}, "
                f"beams {sum(f.kind == 'beam' for f in model.frames)})",
                f"Areas:  {len(model.areas)}",
                f"Sections: {len(model.sections)}",
                f"Materials: {len(model.materials)}",
            ]
            for line in lines:
                self.queue.put(("log", line))
            for warning in pipeline.check_model(model, report):
                self.queue.put(("log", "• " + warning))
            self.queue.put(("status", "SAF checked. Ready to convert."))
            self.queue.put(("busy", False))
        except Exception as exc:  # noqa: BLE001
            self.queue.put(("error", f"Could not read the SAF file:\n{exc}"))
            return

    def _on_convert(self) -> None:
        if self.busy or not self._require_saf():
            return
        if not self.out_path:
            self._browse_out()
            return
        self._set_busy(True)
        threading.Thread(target=self._convert_worker, daemon=True).start()

    def _convert_worker(self) -> None:
        import comtypes  # type: ignore

        try:
            comtypes.CoInitialize()

            shell_txt = self.shell_var.get().strip()
            shell = Path(shell_txt) if shell_txt else None
            if shell is not None and not shell.exists():
                raise FileNotFoundError(f"Base model not found: {shell}")

            self.queue.put(("status", "Checking environment…"))
            self._env_check(shell)

            self.queue.put(("status", "Reading SAF…"))
            model, report = pipeline.load_saf(self.saf_path)
            for warning in pipeline.check_model(model, report):
                self.queue.put(("log", "• " + warning))

            self.queue.put(("status", "Starting ETABS…"))
            client = pipeline.connect()

            self.queue.put(("status", "Building model…"))
            summary = pipeline.build_model(
                client, model, self.out_path,
                shell=shell,
                log=lambda m: self.queue.put(("log", m)),
                reload_test=True,
                reload_timeout=180.0,
            )

            self.queue.put(("status", "Verifying saved model…"))
            from .validator import compare_model_to_saf
            code = compare_model_to_saf(self.saf_path, self.out_path)
            if code == 0:
                msg = (f"Done.\n\nModel saved to:\n{self.out_path}\n\n"
                       f"Joints {summary.joints}, frames {summary.frames}, "
                       f"areas {summary.areas}.\nVerification: PASS.")
                self.queue.put(("done", (True, msg)))
            else:
                msg = (f"Saved to:\n{self.out_path}\n\nVerification flagged "
                       "differences — check the log above.")
                self.queue.put(("done", (False, msg)))
        except Exception as exc:  # noqa: BLE001
            self.queue.put(("error", f"Conversion failed:\n{exc}"))
        finally:
            try:
                comtypes.CoUninitialize()
            except Exception:  # noqa: BLE001
                pass

    @staticmethod
    def _env_check(shell: Optional[Path]) -> None:
        base = shell if shell is not None else config.DEFAULT_SHELL
        if not base.exists():
            raise FileNotFoundError(f"Base model missing: {base}")
        config.find_etabs_exe()  # raises if ETABS is not installed


def main() -> int:
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
