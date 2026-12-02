"""Tkinter screen. The USB barcode scanner acts as a keyboard: it types the
digits and presses Enter, so we buffer keystrokes on the root window.

For testing without a reader, type  t:04A1B2C3  and press Enter to fake a tap.
"""
import queue
import tkinter as tk

COLORS = {
    "idle": ("#1f2933", "#ffffff"),
    "prompt": ("#1d4ed8", "#ffffff"),
    "ok": ("#15803d", "#ffffff"),
    "removed": ("#b45309", "#ffffff"),
    "error": ("#b91c1c", "#ffffff"),
}
BUTTON_LABELS = {"no_barcode": "No barcode", "cancel": "Cancel", "undo": "Undo",
                 "new": "Something new"}


class App:
    def __init__(self, controller, tag_queue, fullscreen=False):
        self.c = controller
        self.tags = tag_queue
        self.buffer = ""

        self.root = tk.Tk()
        self.root.title("FreezeTag")
        if fullscreen:
            # On Pi OS Lite there's no window manager, so "-fullscreen" does
            # nothing. Size the window to the whole screen ourselves.
            w, h = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            self.root.overrideredirect(True)
            self.root.geometry(f"{w}x{h}+0+0")
            self.root.attributes("-fullscreen", True)
            self.root.config(cursor="none")
            self.root.focus_force()  # no WM to give us keyboard focus for the scanner
        else:
            self.root.geometry("800x480")

        wrap = (self.root.winfo_screenwidth() if fullscreen else 800) - 40
        self.frame = tk.Frame(self.root)
        self.frame.pack(fill="both", expand=True)
        self.title = tk.Label(self.frame, font=("Helvetica", 40, "bold"), wraplength=wrap)
        self.title.pack(expand=True, fill="both", padx=20, pady=(40, 0))
        self.subtitle = tk.Label(self.frame, font=("Helvetica", 22), wraplength=wrap)
        self.subtitle.pack(fill="x", padx=20, pady=10)
        self.choice_grid = tk.Frame(self.frame)
        self.choice_grid.pack(pady=(0, 10))
        self.button_row = tk.Frame(self.frame)
        self.button_row.pack(pady=(0, 30))

        self.root.bind("<Key>", self.on_key)
        self.root.bind("<Escape>", lambda e: self.root.destroy())
        self.shown = None
        self.render(self.c.view)
        self.root.after(100, self.poll)

    def on_key(self, event):
        if event.keysym in ("Return", "KP_Enter"):
            text, self.buffer = self.buffer.strip(), ""
            if text.lower().startswith("t:"):
                self.render(self.c.on_tag(text[2:].strip().upper()))
            elif text:
                self.render(self.c.on_barcode(text))
        elif event.char and event.char.isprintable():
            self.buffer += event.char

    def press(self, name):
        self.render(self.c.on_button(name))

    def poll(self):
        try:
            while True:
                self.render(self.c.on_tag(self.tags.get_nowait()))
        except queue.Empty:
            pass
        self.render(self.c.tick())
        self.root.after(100, self.poll)

    def render(self, view):
        key = (view.title, view.subtitle, view.kind, tuple(view.buttons), tuple(view.choices))
        if key == self.shown:
            return
        self.shown = key
        bg, fg = COLORS.get(view.kind, COLORS["idle"])
        for w in (self.frame, self.title, self.subtitle, self.choice_grid, self.button_row):
            w.config(bg=bg)
        self.title.config(text=view.title, fg=fg)
        self.subtitle.config(text=view.subtitle, fg=fg)
        for child in self.button_row.winfo_children() + self.choice_grid.winfo_children():
            child.destroy()
        for i, (product_id, label) in enumerate(view.choices):
            tk.Button(self.choice_grid, text=label, font=("Helvetica", 18), width=13, height=2,
                      wraplength=220, takefocus=0,
                      command=lambda n=f"pick:{product_id}": self.press(n)
                      ).grid(row=i // 3, column=i % 3, padx=6, pady=4)
        for name in view.buttons:
            small = bool(view.choices)  # leave room for the quick picks
            tk.Button(self.button_row, text=BUTTON_LABELS[name], font=("Helvetica", 20 if small else 24),
                      width=12 if small else 10, height=1 if small else 2, pady=8 if small else 1,
                      takefocus=0,
                      command=lambda n=name: self.press(n)).pack(side="left", padx=15)

    def run(self):
        self.root.mainloop()
