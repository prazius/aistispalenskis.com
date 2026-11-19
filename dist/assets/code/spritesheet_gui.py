#!/usr/bin/env python3
import os, math, json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk

# ---------- Core logic (adapted from CLI) ----------

ANCHOR_CHOICES = {
    "center": (0.5, 0.5),
    "top_left": (0.0, 0.0),
    "top_center": (0.5, 0.0),
    "top_right": (1.0, 0.0),
    "middle_left": (0.0, 0.5),
    "middle_right": (1.0, 0.5),
    "bottom_left": (0.0, 1.0),
    "bottom_center": (0.5, 1.0),
    "bottom_right": (1.0, 1.0),
}

def parse_size(s):
    if not s:
        return None
    w, h = s.lower().split("x")
    return int(w), int(h)

def next_power_of_two(x):
    return 1 if x <= 1 else 2**(x - 1).bit_length()

def alpha_trim_bbox(img: Image.Image):
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    alpha = img.split()[-1]
    return alpha.getbbox()

def load_frames(in_dir: Path):
    files = sorted([p for p in in_dir.iterdir() if p.suffix.lower() in (".png", ".webp")])
    frames = []
    for p in files:
        try:
            img = Image.open(p).convert("RGBA")
            frames.append((p.name, img))
        except Exception:
            pass
    return frames

def compute_canvas(frames, do_trim, forced_canvas):
    if forced_canvas:
        return forced_canvas
    max_w = 1
    max_h = 1
    for _, img in frames:
        if do_trim:
            bbox = alpha_trim_bbox(img)
            if bbox:
                w = bbox[2] - bbox[0]
                h = bbox[3] - bbox[1]
            else:
                w = h = 1
        else:
            w, h = img.size
        max_w = max(max_w, w)
        max_h = max(max_h, h)
    return (max_w, max_h)

def place_on_canvas(src_img, canvas_size, do_trim, anchor_norm):
    W, H = canvas_size
    canvas = Image.new("RGBA", (W, H), (0,0,0,0))

    if do_trim:
        bbox = alpha_trim_bbox(src_img)
        if bbox:
            x0, y0, x1, y1 = bbox
            trimmed = src_img.crop(bbox)
            src_w, src_h = src_img.size
            trim_w, trim_h = trimmed.size
            ax = anchor_norm[0] * (src_w - 1)
            ay = anchor_norm[1] * (src_h - 1)
            ax_trim = ax - x0
            ay_trim = ay - y0
        else:
            trimmed = Image.new("RGBA", (1,1), (0,0,0,0))
            src_w, src_h = src_img.size
            trim_w, trim_h = 1, 1
            ax_trim = 0
            ay_trim = 0
    else:
        trimmed = src_img
        src_w, src_h = src_img.size
        trim_w, trim_h = src_w, src_h
        ax_trim = anchor_norm[0] * (trim_w - 1)
        ay_trim = anchor_norm[1] * (trim_h - 1)

    Ax = anchor_norm[0] * (W - 1)
    Ay = anchor_norm[1] * (H - 1)
    paste_x = int(round(Ax - ax_trim))
    paste_y = int(round(Ay - ay_trim))
    canvas.alpha_composite(trimmed, (paste_x, paste_y))

    metadata = {
        "frame": {"x": 0, "y": 0, "w": W, "h": H},
        "spriteSourceSize": {"x": paste_x, "y": paste_y, "w": trim_w, "h": trim_h},
        "sourceSize": {"w": src_w, "h": src_h},
        "pivot": {"x": anchor_norm[0], "y": anchor_norm[1]},
    }
    return canvas, metadata

def build_sheet(frames, do_trim, anchor_norm, canvas_size, cols, spacing, pad, pot):
    # Pre-compose each frame onto a uniform canvas
    canvases = []
    meta = {"frames": {}, "meta": {"app": "spritesheet_gui", "version": "1.0"}}
    for name, img in frames:
        can, md = place_on_canvas(img, canvas_size, do_trim, anchor_norm)
        canvases.append((name, can, md))

    N = len(canvases)
    cols = max(1, cols if cols else N)
    rows = math.ceil(N / cols)
    Wc, Hc = canvas_size

    sheet_w = pad*2 + cols*Wc + (cols-1)*spacing
    sheet_h = pad*2 + rows*Hc + (rows-1)*spacing
    sheet = Image.new("RGBA", (sheet_w, sheet_h), (0,0,0,0))

    for i, (name, can, md) in enumerate(canvases):
        r = i // cols
        c = i % cols
        x = pad + c*(Wc + spacing)
        y = pad + r*(Hc + spacing)
        sheet.alpha_composite(can, (x, y))
        meta["frames"][name] = {
            "frame": {"x": x, "y": y, "w": Wc, "h": Hc},
            "spriteSourceSize": md["spriteSourceSize"],
            "sourceSize": md["sourceSize"],
            "pivot": md["pivot"],
        }

    if pot:
        pot_w = next_power_of_two(sheet_w)
        pot_h = next_power_of_two(sheet_h)
        if pot_w != sheet_w or pot_h != sheet_h:
            pot_img = Image.new("RGBA", (pot_w, pot_h), (0,0,0,0))
            pot_img.alpha_composite(sheet, (0,0))
            sheet = pot_img
            meta["meta"]["powerOfTwoExpanded"] = True
            meta["meta"]["sheetSize"] = {"w": pot_w, "h": pot_h}
        else:
            meta["meta"]["sheetSize"] = {"w": sheet_w, "h": sheet_h}
    else:
        meta["meta"]["sheetSize"] = {"w": sheet_w, "h": sheet_h}

    return sheet, meta

# ---------- GUI ----------

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Sprite Sheet Maker")
        self.geometry("1100x700")
        self.minsize(1000, 650)

        self.frames_dir = tk.StringVar()
        self.out_png = tk.StringVar()
        self.out_json = tk.StringVar()
        self.trim = tk.BooleanVar(value=True)
        self.anchor_choice = tk.StringVar(value="bottom_center")
        self.pivot_x = tk.DoubleVar(value=0.5)
        self.pivot_y = tk.DoubleVar(value=1.0)
        self.canvas_str = tk.StringVar(value="")  # e.g. "96x96"
        self.cols = tk.IntVar(value=0)            # 0 = single row
        self.spacing = tk.IntVar(value=0)
        self.pad = tk.IntVar(value=0)
        self.pot = tk.BooleanVar(value=False)
        self.write_json = tk.BooleanVar(value=False)

        self.frames_cache = []   # (name, PIL.Image)
        self.preview_sheet_imgtk = None
        self.preview_frame_imgtk = None

        self._build_ui()

    def _build_ui(self):
        root = ttk.Frame(self); root.pack(fill="both", expand=True, padx=8, pady=8)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(1, weight=1)

        # Top: Input/Output paths
        path_frame = ttk.LabelFrame(root, text="Paths")
        path_frame.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0,8))
        for i in range(4):
            path_frame.columnconfigure(i, weight=1 if i==1 else 0)

        ttk.Label(path_frame, text="Frames folder:").grid(row=0, column=0, sticky="w", padx=6, pady=6)
        ttk.Entry(path_frame, textvariable=self.frames_dir).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(path_frame, text="Browse...", command=self.on_browse_frames).grid(row=0, column=2, padx=6)

        ttk.Label(path_frame, text="Output PNG:").grid(row=1, column=0, sticky="w", padx=6, pady=6)
        ttk.Entry(path_frame, textvariable=self.out_png).grid(row=1, column=1, sticky="ew", padx=6)
        ttk.Button(path_frame, text="Browse...", command=self.on_browse_out_png).grid(row=1, column=2, padx=6)

        ttk.Checkbutton(path_frame, text="Also write JSON", variable=self.write_json,
                        command=self._toggle_json).grid(row=2, column=0, sticky="w", padx=6)
        ttk.Entry(path_frame, textvariable=self.out_json, state="disabled").grid(row=2, column=1, sticky="ew", padx=6)
        ttk.Button(path_frame, text="Browse...", command=self.on_browse_out_json, state="disabled").grid(row=2, column=2, padx=6)

        # Left: Options
        opts = ttk.LabelFrame(root, text="Options")
        opts.grid(row=1, column=0, sticky="nsw")
        for i in range(2):
            opts.columnconfigure(i, weight=1)

        ttk.Checkbutton(opts, text="Trim transparent borders", variable=self.trim, command=self.update_preview).grid(row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(8,4))

        ttk.Label(opts, text="Anchor preset:").grid(row=1, column=0, sticky="w", padx=8)
        anchor_cb = ttk.Combobox(opts, textvariable=self.anchor_choice, state="readonly",
                                 values=list(ANCHOR_CHOICES.keys()))
        anchor_cb.grid(row=1, column=1, sticky="ew", padx=8, pady=4)
        anchor_cb.bind("<<ComboboxSelected>>", lambda e: self.update_preview())

        ttk.Label(opts, text="Custom pivot (0..1):").grid(row=2, column=0, sticky="w", padx=8)
        pv_frame = ttk.Frame(opts); pv_frame.grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        ttk.Label(pv_frame, text="X").pack(side="left")
        pvx = ttk.Entry(pv_frame, width=6, textvariable=self.pivot_x); pvx.pack(side="left", padx=(4,8))
        ttk.Label(pv_frame, text="Y").pack(side="left")
        pvy = ttk.Entry(pv_frame, width=6, textvariable=self.pivot_y); pvy.pack(side="left")
        for w in (pvx, pvy):
            w.bind("<FocusOut>", lambda e: self.update_preview())
            w.bind("<Return>", lambda e: self.update_preview())

        ttk.Label(opts, text="Canvas (WxH, blank=auto)").grid(row=3, column=0, sticky="w", padx=8)
        ce = ttk.Entry(opts, textvariable=self.canvas_str); ce.grid(row=3, column=1, sticky="ew", padx=8, pady=4)
        ce.bind("<FocusOut>", lambda e: self.update_preview())
        ce.bind("<Return>", lambda e: self.update_preview())

        ttk.Label(opts, text="Columns (0=single row)").grid(row=4, column=0, sticky="w", padx=8)
        cols_e = ttk.Entry(opts, textvariable=self.cols, width=8); cols_e.grid(row=4, column=1, sticky="w", padx=8, pady=4)
        cols_e.bind("<FocusOut>", lambda e: self.update_preview())
        cols_e.bind("<Return>", lambda e: self.update_preview())

        ttk.Label(opts, text="Spacing (px)").grid(row=5, column=0, sticky="w", padx=8)
        sp_e = ttk.Entry(opts, textvariable=self.spacing, width=8); sp_e.grid(row=5, column=1, sticky="w", padx=8, pady=4)
        sp_e.bind("<FocusOut>", lambda e: self.update_preview())
        sp_e.bind("<Return>", lambda e: self.update_preview())

        ttk.Label(opts, text="Padding (px)").grid(row=6, column=0, sticky="w", padx=8)
        pd_e = ttk.Entry(opts, textvariable=self.pad, width=8); pd_e.grid(row=6, column=1, sticky="w", padx=8, pady=4)
        pd_e.bind("<FocusOut>", lambda e: self.update_preview())
        pd_e.bind("<Return>", lambda e: self.update_preview())

        ttk.Checkbutton(opts, text="Power-of-two sheet", variable=self.pot, command=self.update_preview).grid(row=7, column=0, columnspan=2, sticky="w", padx=8, pady=(4,8))

        ttk.Button(opts, text="Refresh Preview", command=self.update_preview).grid(row=8, column=0, columnspan=2, pady=6, padx=8, sticky="ew")
        ttk.Button(opts, text="Export", command=self.on_export).grid(row=9, column=0, columnspan=2, pady=(0,12), padx=8, sticky="ew")

        # Right: Preview area
        prev = ttk.LabelFrame(root, text="Preview")
        prev.grid(row=1, column=1, sticky="nsew", padx=(8,0))
        prev.columnconfigure(0, weight=1)
        prev.rowconfigure(1, weight=1)

        self.info_lbl = ttk.Label(prev, text="Load a frames folder to preview.")
        self.info_lbl.grid(row=0, column=0, sticky="w", padx=8, pady=4)

        # a) First-frame preview (post-trim & re-anchor)
        fr_card = ttk.Frame(prev)
        fr_card.grid(row=1, column=0, sticky="nsew", padx=8, pady=8)
        fr_card.columnconfigure(0, weight=1)
        ttk.Label(fr_card, text="First Frame (normalized canvas)").pack(anchor="w")
        self.first_frame_canvas = tk.Canvas(fr_card, width=300, height=300, bg="#333333", highlightthickness=0)
        self.first_frame_canvas.pack(fill="both", expand=True, pady=(4,8))

        # b) Sheet preview (scaled to fit)
        sh_card = ttk.Frame(prev)
        sh_card.grid(row=2, column=0, sticky="nsew", padx=8, pady=(0,8))
        sh_card.columnconfigure(0, weight=1)
        sh_card.rowconfigure(1, weight=1)
        ttk.Label(sh_card, text="Sheet Layout Preview").grid(row=0, column=0, sticky="w")
        self.sheet_canvas = tk.Canvas(sh_card, bg="#222222", highlightthickness=0)
        self.sheet_canvas.grid(row=1, column=0, sticky="nsew", pady=(4,0))

        # react to resizing to redraw the previews
        self.sheet_canvas.bind("<Configure>", lambda e: self.redraw_sheet_preview())

    # ----- UI handlers -----

    def _toggle_json(self):
        # Enable/disable JSON path inputs
        for w in self.children_of_text("Paths"):
            pass
        # Simpler: directly access widgets by walking path_frame's children
        # but we kept it lightweight: flip state by looking up the last two widgets we created
        state = "normal" if self.write_json.get() else "disabled"
        # crude search for the JSON widgets within the "Paths" frame
        for child in self.winfo_children():
            if isinstance(child, ttk.Frame):
                for sub in child.winfo_children():
                    if isinstance(sub, ttk.LabelFrame) and sub.cget("text") == "Paths":
                        entries = sub.winfo_children()
                        # row=2: [label, entry, button]
                        entries[4].configure(state=state)  # Entry (index might shift if you edit layout)
                        entries[5].configure(state=state)  # Button
                        return

    def on_browse_frames(self):
        d = filedialog.askdirectory(title="Select frames folder")
        if d:
            self.frames_dir.set(d)
            self.load_frames_and_preview()

    def on_browse_out_png(self):
        f = filedialog.asksaveasfilename(title="Export PNG", defaultextension=".png",
                                         filetypes=[("PNG", "*.png")])
        if f:
            self.out_png.set(f)

    def on_browse_out_json(self):
        f = filedialog.asksaveasfilename(title="Export JSON", defaultextension=".json",
                                         filetypes=[("JSON", "*.json")])
        if f:
            self.out_json.set(f)

    def load_frames_and_preview(self):
        d = Path(self.frames_dir.get())
        if not d.exists():
            messagebox.showerror("Error", "Folder does not exist.")
            return
        self.frames_cache = load_frames(d)
        if not self.frames_cache:
            self.info_lbl.config(text="No PNG/WEBP frames found.")
        else:
            self.info_lbl.config(text=f"Loaded {len(self.frames_cache)} frames.")
        self.update_preview()

    def _get_anchor(self):
        # preset takes priority; if user wants pure custom, set preset to something and edit pivot
        preset = self.anchor_choice.get()
        ax, ay = ANCHOR_CHOICES.get(preset, (self.pivot_x.get(), self.pivot_y.get()))
        # blend in custom pivot if user changed it
        try:
            ax = float(self.pivot_x.get())
            ay = float(self.pivot_y.get())
        except Exception:
            pass
        # clamp
        ax = max(0.0, min(1.0, ax))
        ay = max(0.0, min(1.0, ay))
        return (ax, ay)

    def gather_options(self):
        do_trim = self.trim.get()
        anchor = self._get_anchor()
        cvs = None
        s = self.canvas_str.get().strip()
        if s:
            try:
                cvs = parse_size(s)
            except Exception:
                messagebox.showerror("Error", "Canvas must be like 96x96 or left blank.")
                return None
        cols = max(0, int(self.cols.get()))
        spacing = max(0, int(self.spacing.get()))
        pad = max(0, int(self.pad.get()))
        pot = self.pot.get()
        return do_trim, anchor, cvs, cols, spacing, pad, pot

    def update_preview(self):
        if not self.frames_cache:
            self.redraw_first_frame(None)
            self.sheet_canvas.delete("all")
            return
        opts = self.gather_options()
        if not opts:
            return
        do_trim, anchor, cvs, cols, spacing, pad, pot = opts
        canvas_size = compute_canvas(self.frames_cache, do_trim, cvs)

        # first-frame preview
        first_name, first_img = self.frames_cache[0]
        first_canvas, _ = place_on_canvas(first_img, canvas_size, do_trim, anchor)
        self.redraw_first_frame(first_canvas, anchor)

        # a small sheet build for preview (uses all frames but we scale down to fit canvas)
        sheet, _ = build_sheet(self.frames_cache, do_trim, anchor, canvas_size, cols, spacing, pad, pot)
        self.redraw_sheet_preview(sheet)

    def redraw_first_frame(self, pil_img, anchor=None):
        self.first_frame_canvas.delete("all")
        if pil_img is None:
            return
        # Fit into the first_frame_canvas
        cw = self.first_frame_canvas.winfo_width() or 300
        ch = self.first_frame_canvas.winfo_height() or 300
        iw, ih = pil_img.size
        scale = min(cw / iw, ch / ih, 1.0)
        disp = pil_img if scale == 1.0 else pil_img.resize((max(1,int(iw*scale)), max(1,int(ih*scale))), Image.NEAREST)
        self.preview_frame_imgtk = ImageTk.PhotoImage(disp)
        x = cw//2; y = ch//2
        self.first_frame_canvas.create_image(x, y, image=self.preview_frame_imgtk)
        # draw pivot crosshair
        if anchor:
            px = int(anchor[0] * (disp.width - 1))
            py = int(anchor[1] * (disp.height - 1))
            # offset to center image on canvas
            ox = x - disp.width//2
            oy = y - disp.height//2
            px += ox; py += oy
            self.first_frame_canvas.create_line(px-6, py, px+6, py, fill="#00ff00")
            self.first_frame_canvas.create_line(px, py-6, px, py+6, fill="#00ff00")

    def redraw_sheet_preview(self, sheet_img=None):
        # If called from Configure, reuse last built image if we have it
        if sheet_img is None and hasattr(self, "_last_sheet_img"):
            sheet_img = self._last_sheet_img
        if sheet_img is None:
            return
        self._last_sheet_img = sheet_img

        self.sheet_canvas.delete("all")
        cw = self.sheet_canvas.winfo_width()
        ch = self.sheet_canvas.winfo_height()
        if cw <= 2 or ch <= 2:
            return
        iw, ih = sheet_img.size
        scale = min(cw / iw, ch / ih, 1.0)
        disp = sheet_img if scale == 1.0 else sheet_img.resize((max(1,int(iw*scale)), max(1,int(ih*scale))), Image.NEAREST)
        self.preview_sheet_imgtk = ImageTk.PhotoImage(disp)
        self.sheet_canvas.create_image(cw//2, ch//2, image=self.preview_sheet_imgtk)

        # overlay a faint grid to hint tile bounds if uniform canvas
        # (we infer tile size from first frame if available)
        # This is just a visual helper; no guarantees when spacing/pad vary.
        # We skip calculating exact offsets here to keep it quick.

    def on_export(self):
        if not self.frames_cache:
            messagebox.showerror("Error", "Load a frames folder first.")
            return
        if not self.out_png.get():
            messagebox.showerror("Error", "Choose an output PNG path.")
            return
        opts = self.gather_options()
        if not opts:
            return
        do_trim, anchor, cvs, cols, spacing, pad, pot = opts
        canvas_size = compute_canvas(self.frames_cache, do_trim, cvs)
        sheet, meta = build_sheet(self.frames_cache, do_trim, anchor, canvas_size, cols, spacing, pad, pot)

        try:
            out_png = Path(self.out_png.get())
            out_png.parent.mkdir(parents=True, exist_ok=True)
            sheet.save(out_png)
            if self.write_json.get():
                out_json = Path(self.out_json.get())
                if not out_json:
                    messagebox.showerror("Error", "Choose an output JSON path or untick JSON export.")
                    return
                out_json.parent.mkdir(parents=True, exist_ok=True)
                with open(out_json, "w", encoding="utf-8") as f:
                    json.dump(meta, f, indent=2)
            messagebox.showinfo("Done", f"Exported {out_png.name}" + (" and JSON" if self.write_json.get() else ""))
        except Exception as e:
            messagebox.showerror("Error", str(e))

if __name__ == "__main__":
    App().mainloop()
