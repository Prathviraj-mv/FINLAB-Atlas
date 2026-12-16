"""Inspect a local 8-bit WGS84 UTM orthophoto against independent survey points."""
import math
from contextlib import ExitStack
from queue import Queue, Empty
from threading import Thread
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

# PyCharm's "Run Current File" uses the project SDK, which also runs the other labs.
if __name__ == "__main__":
    from importlib.util import find_spec
    if find_spec("rasterio") is None:
        import subprocess
        survey_python = Path(__file__).resolve().parent / ".survey-env" / "Scripts" / "python.exe"
        if survey_python.is_file() and survey_python.resolve() != Path(sys.executable).resolve():
            raise SystemExit(subprocess.call([str(survey_python), "-B", str(Path(__file__).resolve()), *sys.argv[1:]]))
        raise SystemExit("Rasterio is missing. Select the survey environment in PyCharm or install Rasterio in that interpreter.")

import numpy as np
import rasterio
from rasterio.enums import ColorInterp, Resampling
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
from PIL import Image, ImageTk
from satellite_map import CREDIT, fetch_wms, map_bounds


def online_raster(image, bounds, latitude, longitude, resources):
    """Keep the source georeference and mask while displaying in local UTM metres."""
    zone = min(60, int((longitude + 180) // 6) + 1)
    epsg = (32600 if latitude >= 0 else 32700) + zone
    memory = resources.enter_context(MemoryFile())
    with memory.open(driver="GTiff", width=image.width, height=image.height, count=4,
                     dtype="uint8", crs="EPSG:3857", photometric="RGB",
                     transform=from_bounds(*bounds, image.width, image.height)) as dst:
        dst.write(np.moveaxis(np.asarray(image), 2, 0))
        dst.colorinterp = (ColorInterp.red, ColorInterp.green, ColorInterp.blue, ColorInterp.alpha)
    src = resources.enter_context(memory.open())
    return resources.enter_context(WarpedVRT(src, crs=f"EPSG:{epsg}", src_alpha=4,
                                              resampling=Resampling.bilinear))


def survey_bands(ds):
    epsg = ds.crs.to_epsg() if ds.crs else None
    if epsg not in range(32601, 32661) and epsg not in range(32701, 32761):
        raise ValueError("Open an orthophoto in WGS 84 / UTM. Both survey coordinates must use the displayed CRS.")
    if not all(math.isfinite(v) for v in ds.transform) or ds.transform.is_degenerate or ds.transform.is_identity:
        raise ValueError("The file needs a valid affine georeference.")
    if ds.count == 1 and ds.colorinterp[0] == ColorInterp.gray:
        bands = [1]
    else:
        colors = list(ds.colorinterp)
        if not all(color in colors for color in (ColorInterp.red, ColorInterp.green, ColorInterp.blue)):
            raise ValueError("Choose a grayscale or RGB orthophoto with labelled color bands.")
        bands = [colors.index(c)+1 for c in (ColorInterp.red, ColorInterp.green, ColorInterp.blue)]
    if any(ds.dtypes[b-1] != "uint8" for b in bands):
        raise ValueError("This viewer supports 8-bit imagery.")
    return bands


class Inspector:
    def __init__(self, root):
        self.root = root
        root.title("Survey map inspector")
        root.geometry("1000x740")
        self.ds = None
        self.resources = ExitStack()
        self.responses = Queue()
        self.busy = False
        self.photo = self.view = None
        self.checks = []
        bar = ttk.Frame(root, padding=8)
        bar.pack(fill="x")
        search = ttk.Frame(root, padding=(10, 4))
        search.pack(fill="x")
        self.location = []
        for label, initial in [("Latitude", "12.97"), ("Longitude", "77.60"), ("Width (km)", "8")]:
            ttk.Label(search, text=label).pack(side="left")
            field = ttk.Entry(search, width=12)
            field.insert(0, initial)
            field.pack(side="left", padx=(3, 12))
            field.bind("<Return>", lambda event: self.acquire())
            self.location.append(field)
        self.load_button = ttk.Button(search, text="Get satellite map", command=self.acquire)
        self.load_button.pack(side="left")
        self.network = tk.StringVar()
        ttk.Label(search, textvariable=self.network, padding=(8,0)).pack(side="left")
        for label, command in [("Open survey GeoTIFF", self.open), ("Fit", self.fit),
                               ("Native pixels", self.native), ("Undo checkpoint", self.undo)]:
            ttk.Button(bar, text=label, command=command).pack(side="left", padx=3)
        self.info = tk.StringVar(value="Enter decimal coordinates to load satellite imagery, or open a local orthophoto.")
        ttk.Label(root, textvariable=self.info, padding=8, wraplength=930).pack(anchor="w")
        self.summary = tk.StringVar(value="No checkpoints measured.")
        ttk.Label(root, textvariable=self.summary, padding=8).pack(side="bottom", anchor="w")
        ttk.Label(root, text="Scroll to zoom · Right-drag to pan · Click a known ground point to compare its survey coordinates", padding=5).pack(side="bottom")
        self.canvas = tk.Canvas(root, bg="#182626", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.render())
        self.canvas.bind("<MouseWheel>", self.zoom)
        self.canvas.bind("<ButtonPress-3>", self.start_pan)
        self.canvas.bind("<B3-Motion>", self.pan)
        self.canvas.bind("<Button-1>", self.check)
        self.drag = None
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after_idle(self.acquire)

    def close(self):
        self.resources.close()
        self.root.destroy()

    def acquire(self):
        if self.busy:
            return
        try:
            lat, lon, km = (float(field.get().strip()) for field in self.location)
            bounds = map_bounds(lat, lon, km)
        except ValueError:
            self.network.set("Use lat −80…80, lon −180…180, width 2…100 km; avoid crossing the date line.")
            return
        self.busy = True
        self.load_button.state(["disabled"])
        self.network.set("Loading EOX imagery…")

        def download():
            try:
                # Near native sampling for small views; bound memory for regional overviews.
                width = max(300, min(1920, 3 * round(km * 100 / 3)))
                image = fetch_wms(bounds, (width, width * 2 // 3), alpha=True)
                if image.getchannel("A").getbbox() is None:
                    raise ValueError("No imagery available in this area.")
                self.responses.put(image)
            except Exception as error:
                self.responses.put(error)

        Thread(target=download, daemon=True).start()
        self.root.after(80, self.receive, lat, lon, km, bounds)

    def receive(self, lat, lon, km, bounds):
        try:
            result = self.responses.get_nowait()
        except Empty:
            self.root.after(80, self.receive, lat, lon, km, bounds)
            return
        self.busy = False
        self.load_button.state(["!disabled"])
        if isinstance(result, Exception):
            self.network.set("Request failed. You can retry.")
            messagebox.showerror("Could not load imagery", str(result))
            return
        with ExitStack() as resources:
            try:
                ds = online_raster(result, bounds, lat, lon, resources)
                bands = survey_bands(ds)
            except (ValueError, OSError, rasterio.errors.RasterioError) as error:
                self.network.set("Could not display imagery.")
                messagebox.showerror("Map error", str(error))
                return
            name = f"{lat:g}°, {lon:g}° · {km:g} km wide · 10 m source imagery\n{CREDIT} · CC BY-NC-SA 4.0"
            self.display(ds, bands, name, resources.pop_all())
        self.network.set("Map loaded")

    def display(self, ds, bands, name, resources):
        self.resources.close()
        self.resources = resources
        self.ds, self.bands = ds, bands
        self.checks.clear()
        self.drag = None
        self.info.set(f"{name} · {ds.crs} · {ds.width} × {ds.height} px · "
                      f"grid spacing {ds.res[0]:.3g} × {ds.res[1]:.3g} m")
        self.fit()
        self.report()

    def open(self):
        if self.busy:
            self.network.set("Please wait for the current map request.")
            return
        path = filedialog.askopenfilename(filetypes=[("Survey GeoTIFF", "*.tif *.tiff")])
        if path:
            try:
                ds = rasterio.open(path, driver="GTiff")
                try:
                    bands = survey_bands(ds)
                except Exception:
                    ds.close()
                    raise
            except (OSError, ValueError, rasterio.errors.RasterioError) as error:
                messagebox.showerror("Could not open orthophoto", str(error))
                return
            resources = ExitStack()
            resources.callback(ds.close)
            self.display(ds, bands, Path(path).name, resources)
            self.network.set("")

    def fit(self):
        if self.ds:
            self.center = (self.ds.width/2, self.ds.height/2)
            self.step = max(self.ds.width/max(1,self.canvas.winfo_width()),
                            self.ds.height/max(1,self.canvas.winfo_height()))
            self.render()

    def native(self):
        if self.ds:
            self.step = 1
            self.render()

    def render(self):
        if not self.ds:
            return
        cw, ch = max(1,self.canvas.winfo_width()), max(1,self.canvas.winfo_height())
        w, h = min(self.ds.width,cw*self.step), min(self.ds.height,ch*self.step)
        x = min(max(0,self.center[0]-w/2), self.ds.width-w)
        y = min(max(0,self.center[1]-h/2), self.ds.height-h)
        self.center = x+w/2, y+h/2
        width, height = max(1,round(w/self.step)), max(1,round(h/self.step))
        self.canvas.delete("all")
        self.view = None
        try:
            data = self.ds.read(self.bands, window=Window(x,y,w,h), masked=True,
                                out_shape=(len(self.bands),height,width), resampling=Resampling.nearest)
        except rasterio.errors.RasterioError as error:
            self.summary.set(f"Could not read this region: {error}")
            return
        pixels = data.filled(0)
        self.photo = ImageTk.PhotoImage(Image.fromarray(pixels[0] if len(pixels)==1 else np.moveaxis(pixels,0,2)))
        ox, oy = (cw-width)//2, (ch-height)//2
        self.view = x, y, w/width, h/height, ox, oy, width, height
        self.canvas.create_image(ox,oy,anchor="nw",image=self.photo)
        for i,(col,row,error) in enumerate(self.checks,1):
            dx, dy = ox+(col-x)*width/w, oy+(row-y)*height/h
            if ox <= dx < ox+width and oy <= dy < oy+height:
                self.canvas.create_oval(dx-4,dy-4,dx+4,dy+4,outline="white",fill="#275b9a")
                self.canvas.create_text(dx+7,dy,anchor="w",fill="white",text=f"{i} · {error:.2f} m")

    def point(self, event):
        if self.view:
            x,y,sx,sy,ox,oy,w,h = self.view
            if ox <= event.x < ox+w and oy <= event.y < oy+h:
                return x+(event.x-ox+0.5)*sx, y+(event.y-oy+0.5)*sy

    def zoom(self, event):
        p = self.point(event)
        if p and event.delta:
            step = max(0.125,min(max(self.ds.shape),self.step*(0.5 if event.delta>0 else 2)))
            self.center = tuple(a+(c-a)*step/self.step for a,c in zip(p,self.center))
            self.step = step
            self.render()

    def start_pan(self, event):
        self.drag = (event.x,event.y,self.center) if self.point(event) else None

    def pan(self, event):
        if self.drag:
            x,y,(cx,cy) = self.drag
            self.center = cx+(x-event.x)*self.step, cy+(y-event.y)*self.step
            self.render()

    def check(self, event):
        if self.busy:
            return
        p = self.point(event)
        if not p:
            return
        if not self.ds.dataset_mask(window=Window(int(p[0]),int(p[1]),1,1)).any():
            messagebox.showinfo("Checkpoint", "Choose a point within valid imagery.")
            return
        answer = simpledialog.askstring("Independent checkpoint",
                                        f"Surveyed easting, northing in metres ({self.ds.crs})")
        if answer is None:
            return
        try:
            east,north = map(float,answer.split(","))
            if not all(map(math.isfinite,(east,north))):
                raise ValueError
        except ValueError:
            messagebox.showerror("Checkpoint", "Enter two finite numbers separated by a comma.")
            return
        mx,my = self.ds.transform*p
        self.checks.append((*p, math.hypot(mx-east,my-north)))
        self.report()
        self.render()

    def undo(self):
        if self.checks:
            self.checks.pop()
            self.report()
            self.render()

    def report(self):
        errors = [entry[2] for entry in self.checks]
        self.summary.set(f"{len(errors)} checkpoints · Last {errors[-1]:.2f} m · "
                         f"Horizontal RMSE {math.sqrt(sum(e*e for e in errors)/len(errors)):.2f} m · "
                         f"Worst {max(errors):.2f} m" if errors else "No checkpoints measured.")


if __name__ == "__main__":
    root = tk.Tk()
    Inspector(root)
    root.mainloop()
