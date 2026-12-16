"""Two synchronized desktop views of a satellite image. All annotations are in memory."""
import queue
import threading
import tkinter as tk
from tkinter import simpledialog, ttk

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageOps, ImageTk

from satellite_map import geographic, online_view, map_bounds, mercator
from route_console import RouteConsole
from terrain_layer import terrain_overview, terrain_view
from structure_layer import fetch_structures, draw_structures
import webbrowser


def feature_overlay(image, features, terrain=None):
    overlay = (Image.composite(terrain.convert("RGB"), image, terrain.getchannel("A")) if terrain is not None
               else ImageOps.colorize(ImageOps.grayscale(image), "#182329", "#9eacae"))
    draw = ImageDraw.Draw(overlay)
    # OpenCV returns the detected corners in descending order of corner response.
    # Draw the strongest group last so it remains visible at overview scale.
    strong_count = (len(features) + 3) // 4
    for index in reversed(range(len(features))):
        x, y = features[index]
        strong = index < strong_count
        r = 2 if strong else 1
        draw.ellipse((x-r, y-r, x+r, y+r), fill="#78ffb4" if strong else "#9ca8b0")
    return overlay


def detect_features(image, terrain=None):
    gray = ImageOps.grayscale(image)
    corners = cv2.goodFeaturesToTrack(np.asarray(gray), maxCorners=450,
                                      qualityLevel=0.025, minDistance=8)
    features = [] if corners is None else [tuple(map(float, xy)) for xy in corners.reshape(-1, 2)]
    return feature_overlay(image, features, terrain), features


def view_box(size, zoom, center):
    w, h = size
    vw, vh = w/zoom, h/zoom
    x = min(max(0, w*center[0]-vw/2), w-vw)
    y = min(max(0, h*center[1]-vh/2), h-vh)
    return x, y, min(w, x+vw), min(h, y+vh)


def viewport_bounds(key):
    area, center, zoom = key
    west, south, east, north = map_bounds(*area, wrap=True)
    left, top, right, bottom = view_box((1, 1), zoom, center)
    return (west+left*(east-west), north-bottom*(north-south),
            west+right*(east-west), north-top*(north-south))


class MapView:
    def __init__(self, window, column, heading, subtitle):
        self.window = window
        self.header = ttk.Frame(window, padding=(14, 10))
        self.header.grid(row=0, column=column, sticky="ew")
        ttk.Label(self.header, text=heading, font=("Segoe UI", 15, "bold")).pack(anchor="w")
        self.subtitle = tk.StringVar(value=subtitle)
        ttk.Label(self.header, textvariable=self.subtitle).pack(anchor="w")
        self.canvas = tk.Canvas(window, width=200, height=150, bg="#182329", highlightthickness=0)
        self.canvas.grid(row=1, column=column, sticky="nsew")
        self.status = tk.StringVar(value="Loading satellite imagery…")
        ttk.Label(window, textvariable=self.status, padding=(12, 5)).grid(row=2, column=column, sticky="w")
        self.image = None
        self.detail = None
        self.transform = None
        self.photo = None

    def render_image(self, zoom, center, structures=None):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if self.image is None or min(width, height) < 2:
            return
        scale = min(width/self.image.width, height/self.image.height)
        size = (max(1, round(self.image.width*scale)), max(1, round(self.image.height*scale)))
        x0, y0 = (width-size[0])//2, (height-size[1])//2
        box = view_box(self.image.size, zoom, center)
        left, top = box[:2]
        sx, sy = size[0]/(box[2]-left), size[1]/(box[3]-top)
        self.transform = (x0-left*sx, y0-top*sy, sx, sy)
        self.visible = (x0, y0, x0+size[0], y0+size[1])
        pixels = (self.detail.resize(size, Image.Resampling.LANCZOS) if self.detail is not None
                  else self.image.resize(size, Image.Resampling.BILINEAR, box))
        if structures is not None:
            draw_structures(pixels, *structures)
        self.photo = ImageTk.PhotoImage(pixels)
        self.canvas.delete("background")
        item = self.canvas.create_image(x0, y0, image=self.photo, anchor="nw", tags="background")
        self.canvas.tag_lower(item)

    def image_point(self, x, y):
        if self.transform is None:
            return None
        left, top, right, bottom = self.visible
        if not (left <= x < right and top <= y < bottom):
            return None
        x0, y0, sx, sy = self.transform
        px, py = (x-x0)/sx, (y-y0)/sy
        if 0 <= px < self.image.width and 0 <= py < self.image.height:
            return (px, py)
        return None

    def screen_point(self, point):
        x0, y0, sx, sy = self.transform
        return x0+point[0]*sx, y0+point[1]*sy

    def draw_points(self, points, selected=None):
        c = self.canvas
        c.delete("annotation")
        if self.transform is None:
            return
        previous = None
        for index, point in enumerate(points, 1):
            x, y = self.screen_point(point)
            if previous:
                c.create_line(*previous, x, y, fill="#91c7ff", width=2, tags="annotation")
            previous = (x, y)
            if index-1 == selected:
                c.create_oval(x-9, y-9, x+9, y+9, outline="#ffce68", width=3, tags="annotation")
            c.create_oval(x-4, y-4, x+4, y+4, fill="#216ace", outline="white", tags="annotation")
            c.create_text(x+8, y-7, text=f"W{index}", fill="white", anchor="w",
                          font=("Segoe UI", 10, "bold"), tags="annotation")
        # Clip marker strokes, labels and lines at the image boundary.
        left, top, right, bottom = self.visible
        w, h = c.winfo_width(), c.winfo_height()
        for box in [(0, 0, w, top), (0, bottom, w, h), (0, top, left, bottom), (right, top, w, bottom)]:
            if box[2] > box[0] and box[3] > box[1]:
                c.create_rectangle(*box, fill=c["bg"], outline="", tags="annotation")


class Demo:
    def __init__(self, root):
        self.root = root
        root.title("Waypoint map studio")
        root.geometry(f"{min(1300,root.winfo_screenwidth()-50)}x{min(790,root.winfo_screenheight()-110)}")
        controls = ttk.Frame(root, padding=(14, 8))
        controls.pack(fill="x")
        self.change = ttk.Button(controls, text="Change area", command=self.choose_area)
        self.change.pack(side="left")
        ttk.Button(controls, text="Enter waypoint…", command=self.enter_waypoint).pack(side="left", padx=6)
        ttk.Button(controls, text="Undo waypoint", command=self.undo).pack(side="left")
        self.generate_button = ttk.Button(controls, text="Generate (Enter)", command=self.generate)
        self.generate_button.pack(side="right")
        self.generate_button.state(["disabled"])
        self.zoom = 1.0
        self.detail_timer = None
        self.detail_busy = False
        self.detail_key = None
        self.detail_results = queue.Queue()
        self.center = (0.5, 0.5)
        self.pan_origin = None
        self.scale_text = tk.StringVar(value="1×")
        for label, factor in [("−", 0.5), ("+", 2), ("Fit", 0)]:
            ttk.Button(controls, text=label, width=4, command=lambda f=factor: self.zoom_by(f)).pack(side="left")
        ttk.Label(controls, textvariable=self.scale_text, padding=(6, 0)).pack(side="left")
        self.credit = tk.StringVar()
        self.base_source = self.detail_source = None
        source = ttk.Label(root, textvariable=self.credit, padding=(12, 4))
        source.pack(side="bottom", fill="x")
        root.bind("<Configure>", lambda e: source.configure(wraplength=max(200, e.width-30))
                  if e.widget is root else None)
        split = ttk.Panedwindow(root, orient="vertical")
        split.pack(fill="both", expand=True)
        panes = ttk.Frame(split)
        split.add(panes, weight=1)
        self.console = RouteConsole(split, self.select_row, self.route_action)
        split.add(self.console.frame, weight=0)
        panes.columnconfigure((0, 1), weight=1, uniform="map")
        panes.rowconfigure(1, weight=1)
        self.left = MapView(panes, 0, "Reference map", "Terrain tint and contours · Green and gray: image corners · Blue: waypoints")
        self.layer = tk.StringVar(value="Terrain + corners")
        layer_bar = ttk.Frame(self.left.header)
        layer_bar.pack(anchor="w", pady=(4, 0))
        selector = ttk.Combobox(layer_bar, state="readonly", textvariable=self.layer,
                                values=("Terrain + corners", "Image corners", "Terrain"), width=17)
        selector.pack(side="left")
        selector.bind("<<ComboboxSelected>>", self.change_layer)
        self.terrain_job = None
        self.detail_terrain_busy = False
        self.detail_terrain = None
        self.detail_terrain_error = ""
        self.terrain_cache = None
        self.terrain_legend = ""
        self.terrain_credit = ttk.Button(layer_bar, text="Terrain data credits",
            command=lambda: webbrowser.open("https://github.com/tilezen/joerd/blob/master/docs/attribution.md"))
        self.terrain_credit.pack(side="left", padx=4)
        self.structures_on = tk.BooleanVar(value=False)
        ttk.Checkbutton(layer_bar, text="Structures", variable=self.structures_on,
                        command=self.sync_structures).pack(side="left", padx=3)
        self.structure_info = ttk.Label(self.left.header, foreground="#275866", cursor="hand2")
        self.structure_info.bind("<Button-1>", lambda e: webbrowser.open("https://www.openstreetmap.org/copyright"))
        self.structure_key = self.structure_busy = self.structure_timer = self.structure_data = None
        self.right = MapView(panes, 1, "Online imagery", "Click to mark · Enter to generate · Scroll to zoom · Right-drag to pan")
        self.left.status.set("Waiting for a waypoint.")
        self.right.canvas.bind("<Button-1>", self.click)
        for key in ("<Return>", "<KP_Enter>"):
            root.bind(key, self.generate)
        for view in (self.left, self.right):
            view.canvas.bind("<Configure>", lambda e, v=view: self.resize(v))
            view.canvas.bind("<MouseWheel>", lambda e, v=view: self.wheel(e, v))
            view.canvas.bind("<ButtonPress-3>", lambda e, v=view: self.start_pan(e, v))
            view.canvas.bind("<B3-Motion>", lambda e, v=view: self.pan(e, v))
            view.canvas.bind("<ButtonRelease-3>", self.end_pan)
        self.points = []
        self.features = []
        self.area = (12.97, 77.60, 8)
        self.area_label = ""
        self.loading = False
        self.results = queue.Queue()
        root.after_idle(lambda: self.fetch(self.area))

    def resize(self, view):
        view.render_image(self.zoom, self.center, self.structure_data if view is self.left else None)
        view.draw_points(self.points, self.console.selected())

    def sync_structures(self):
        if self.structure_timer is not None:
            self.root.after_cancel(self.structure_timer)
            self.structure_timer = None
        self.structure_data = self.structure_key = None
        self.resize(self.left)
        if not self.structures_on.get():
            self.structure_info.pack_forget()
            return
        self.structure_info.pack(anchor="w")
        if self.left.image is None:
            self.structure_info.configure(text="Generate a reference map to show structures.")
            return
        if self.area[2]/self.zoom > 16:
            self.structure_info.configure(text="Zoom to 16 km across or closer for mapped structures.")
            return
        key = (viewport_bounds((self.area, self.center, self.zoom)), self.area[2]/self.zoom <= 2)
        self.structure_key = key
        self.structure_info.configure(text="Loading OpenStreetMap linework…")
        self.structure_timer = self.root.after(500, self.request_structures)

    def request_structures(self):
        self.structure_timer = None
        key = self.structure_key
        if self.structure_busy or not key:
            return
        self.structure_busy = True
        result = queue.Queue()
        def worker():
            try:
                result.put(fetch_structures(*key))
            except Exception as error:
                result.put(error)
        def finish():
            try:
                ways = result.get_nowait()
            except queue.Empty:
                self.root.after(100, finish)
                return
            self.structure_busy = False
            if key != self.structure_key:
                if self.structure_timer is None:
                    self.request_structures()
                return
            if isinstance(ways, Exception):
                self.structure_info.configure(text="Structure service unavailable. Toggle Structures to retry.")
                return
            self.structure_data = (ways, key[0])
            legend = ("Gold: buildings · White: roads · Cyan: waterways" if key[1] else
                      "Major roads and rivers · Zoom to 2 km across for buildings")
            if not ways:
                legend = "No matching mapped structures in this view"
            self.structure_info.configure(text=legend + " · © OpenStreetMap contributors")
            self.resize(self.left)
        threading.Thread(target=worker, daemon=True).start()
        self.root.after(100, finish)

    def coordinates(self, point):
        west, south, east, north = map_bounds(*self.area, wrap=True)
        x, y = point
        return geographic(west+x/self.right.image.width*(east-west), north-y/self.right.image.height*(north-south))

    def select_row(self):
        self.console.controls(len(self.points), self.loading)
        for pane in (self.left, self.right):
            pane.draw_points(self.points, self.console.selected())

    def route_action(self, action):
        idx = self.console.selected()
        if self.loading or idx is None or not 0 <= idx < len(self.points):
            return
        if action == "Edit":
            self.enter_waypoint(idx)
            return
        if action == "Remove":
            self.points.pop(idx)
        else:
            new_idx = idx + (1 if action == "Move down" else -1)
            if not 0 <= new_idx < len(self.points):
                return
            self.points[idx], self.points[new_idx] = self.points[new_idx], self.points[idx]
            idx = new_idx
        self.points_changed(idx)

    def points_changed(self, selected):
        self.console.populate([self.coordinates(point) for point in self.points], selected)
        if not self.points:
            self.clear_generated()
        self.refresh()

    def move_view(self, cx, cy):
        margin = 0.5 / self.zoom
        self.center = tuple(max(margin, min(1-margin, value)) for value in (cx, cy))
        key = (self.area, self.center, self.zoom) if self.zoom > 1 else None
        if key != self.detail_key:
            self.detail_key = key
            self.right.detail = None
            self.left.detail = None
            self.detail_source = None
            self.detail_terrain = None
            self.detail_terrain_error = ""
            self.credit.set(self.base_source.credit)
            self.sync_structures()
            self.refresh()
        if self.detail_timer is not None:
            self.root.after_cancel(self.detail_timer)
            self.detail_timer = None
        for pane in (self.left, self.right):
            self.resize(pane)
        spacing = 1000 * self.area[2] / self.right.image.width
        if key is not None and self.right.detail is None:
            self.scale_text.set(f"{self.zoom:g}× · Loading imagery…")
            self.detail_timer = self.root.after(300, self.request_detail)
        else:
            self.show_spacing(spacing)

    def show_spacing(self, spacing):
        if self.right.detail is not None:
            spacing = 1000 * self.area[2] / self.zoom / self.right.detail.width
        source = self.detail_source or self.base_source
        self.credit.set(source.name + " · " + source.resolution + " · " + source.credit)
        self.scale_text.set(f"{self.zoom:g}× · {spacing:.2f} m/image pixel")

    def request_detail(self):
        self.detail_timer = None
        self.request_terrain_detail()
        if self.detail_busy or self.detail_key is None:
            return
        key = self.detail_key
        bounds = viewport_bounds(key)
        self.detail_busy = True

        def worker():
            try:
                result = online_view(bounds)
            except Exception as error:
                result = error
            self.detail_results.put((key, result))

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(80, self.receive_detail)

    def receive_detail(self):
        try:
            key, result = self.detail_results.get_nowait()
        except queue.Empty:
            self.root.after(80, self.receive_detail)
            return
        self.detail_busy = False
        if key != self.detail_key:
            if self.detail_timer is None and self.detail_key is not None:
                self.request_detail()
            return
        if isinstance(result, Exception):
            self.scale_text.set(f"{self.zoom:g}× · Detail unavailable · showing overview")
            return
        self.right.detail, self.detail_source = result
        self.resize(self.right)
        self.update_left_detail()
        self.show_spacing(1000 * self.area[2] / self.right.image.width)

    def update_left_detail(self):
        if self.left.image is None or self.detail_key is None:
            return
        mode = self.layer.get()
        terrain = None
        box = view_box(self.right.image.size, self.zoom, self.center)
        size = self.right.image.size
        if mode != "Image corners":
            terrain = (self.detail_terrain[0] if self.detail_terrain is not None else
                       self.terrain_cache[1].resize(size, Image.Resampling.BILINEAR, box))
        if mode == "Terrain":
            self.left.detail = terrain.convert("RGB")
        else:
            photo = self.right.detail or self.right.image.resize(size, Image.Resampling.BILINEAR, box)
            self.left.detail, _ = detect_features(photo, terrain)
        self.resize(self.left)

    def request_terrain_detail(self):
        if (self.detail_key is None or self.layer.get() == "Image corners" or self.left.image is None
                or self.detail_terrain_busy or self.detail_terrain is not None):
            return
        key = self.detail_key
        size = self.right.image.size
        result = queue.Queue()
        self.detail_terrain_busy = True
        def worker():
            try:
                result.put(terrain_view(viewport_bounds(key), size))
            except Exception as error:
                result.put(error)
        def finish():
            try:
                value = result.get_nowait()
            except queue.Empty:
                self.root.after(100, finish)
                return
            self.detail_terrain_busy = False
            if self.detail_key != key:
                if self.detail_timer is None:
                    self.request_terrain_detail()
                return
            if isinstance(value, Exception):
                self.detail_terrain_error = "Detail unavailable · showing overview terrain"
            else:
                self.detail_terrain_error = ""
                self.detail_terrain = value
                self.update_left_detail()
            self.refresh()
        threading.Thread(target=worker, daemon=True).start()
        self.root.after(100, finish)

    def zoom_by(self, factor, anchor=None):
        if self.right.image is None:
            return
        old = self.zoom
        self.zoom = max(1, min(128, old*factor)) if factor else 1
        ax, ay = self.center if anchor is None else anchor
        self.move_view(ax+(self.center[0]-ax)*old/self.zoom, ay+(self.center[1]-ay)*old/self.zoom)

    def wheel(self, event, view):
        p = view.image_point(event.x, event.y)
        if p is not None and event.delta:
            self.zoom_by(2 if event.delta > 0 else 0.5, (p[0]/view.image.width, p[1]/view.image.height))

    def start_pan(self, event, view):
        if view.image_point(event.x, event.y) is not None:
            self.pan_origin = (event.x, event.y, self.center)

    def pan(self, event, view):
        if self.pan_origin is None or view.transform is None:
            return
        x, y, (cx, cy) = self.pan_origin
        _, _, sx, sy = view.transform
        self.move_view(cx+(x-event.x)/(sx*view.image.width), cy+(y-event.y)/(sy*view.image.height))

    def end_pan(self, event):
        self.pan_origin = None

    def choose_area(self):
        answer = simpledialog.askstring("Change area", "Latitude, longitude, width in km (2–100)\nExample: 12.97, 77.60, 8",
                                        initialvalue=", ".join(map(str, self.area)), parent=self.root)
        if answer is None:
            return
        try:
            latitude, longitude, width = map(float, answer.split(","))
        except ValueError:
            self.right.status.set("Enter three numbers separated by commas.")
            return
        self.fetch((latitude, longitude, width))

    def fetch(self, area):
        if self.loading:
            return
        self.loading = True
        self.console.controls(len(self.points), True)
        self.change.state(["disabled"])
        self.generate_button.state(["disabled"])
        self.right.status.set("Loading satellite imagery…")
        def worker():
            try:
                self.results.put(online_view(map_bounds(*area, wrap=True)))
            except Exception as error:
                self.results.put(error)
        threading.Thread(target=worker, daemon=True).start()
        self.root.after(80, self.finish_load, area)

    def finish_load(self, area):
        try:
            result = self.results.get_nowait()
        except queue.Empty:
            self.root.after(80, self.finish_load, area)
            return
        self.change.state(["!disabled"])
        self.loading = False
        if isinstance(result, Exception):
            self.refresh()
            self.right.status.set(f"Map load failed. Use Change area to retry. {str(result)[:85]}")
            return
        self.right.image, self.base_source = result
        self.detail_key = self.right.detail = self.detail_source = None
        self.detail_terrain = None
        self.detail_terrain_error = ""
        self.area = area
        self.area_label = f"{area[0]:g}°, {area[1]:g}°  ·  {area[2]:g} km across"
        self.points.clear()
        self.console.populate([], None)
        self.clear_generated()
        self.zoom_by(0)
        self.refresh()

    def click(self, event):
        if self.loading:
            return
        point = self.right.image_point(event.x, event.y)
        if point is None:
            return
        self.add_point(point)
        self.right.canvas.focus_set()

    def enter_waypoint(self, index=None):
        if self.loading or self.right.image is None:
            return
        initial = self.area[:2] if index is None else self.coordinates(self.points[index])
        title = "Enter waypoint" if index is None else f"Edit W{index+1}"
        value = simpledialog.askstring(title, "Latitude, longitude (decimal degrees)",
                                       initialvalue=f"{initial[0]:.8f}, {initial[1]:.8f}", parent=self.root)
        if value is None:
            return
        try:
            lat, lon = map(float, value.split(","))
            if not (-85.0511 <= lat <= 85.0511 and -180 <= lon <= 180):
                raise ValueError
        except ValueError:
            self.right.status.set("Enter latitude and longitude in decimal degrees.")
            return
        west, south, east, north = map_bounds(*self.area, wrap=True)
        mx, my = mercator(lat, lon)
        world_width = mercator(0, 180)[0] * 2
        mx += round(((west+east)/2-mx)/world_width)*world_width
        if not (west <= mx < east and south < my <= north):
            self.right.status.set("Waypoint outside this map. Use Change area to view it.")
            return
        point = ((mx-west)/(east-west)*self.right.image.width, (north-my)/(north-south)*self.right.image.height)
        if index is None:
            self.add_point(point)
        else:
            self.points[index] = point
            self.points_changed(index)

    def add_point(self, point):
        self.points.append(point)
        self.points_changed(len(self.points)-1)

    def clear_generated(self):
        self.terrain_job = None
        self.left.canvas.delete("all")
        self.left.image = self.left.photo = self.left.transform = None
        self.left.detail = None
        self.features = []
        self.sync_structures()

    def change_layer(self, event=None):
        regenerate = self.left.image is not None or self.terrain_job is not None
        self.clear_generated()
        if self.layer.get() != "Image corners":
            self.left.subtitle.set("Terrain tint and contours · Green and gray: image corners · Blue: waypoints"
                                   if self.layer.get() == "Terrain + corners" else
                                   "Elevation overview · Green low, tan high · Fixed northwest light")
            self.terrain_credit.pack(side="left", padx=4)
        else:
            self.left.subtitle.set("Green: strongest image corners · Gray: other corners · Blue: waypoints")
            self.terrain_credit.pack_forget()
        self.refresh()
        if regenerate:
            self.generate()

    def display_terrain(self):
        _, terrain, self.terrain_legend = self.terrain_cache
        if self.layer.get() == "Terrain + corners":
            self.left.image, self.features = detect_features(self.right.image, terrain)
        else:
            self.left.image = terrain.convert("RGB")
        self.resize(self.left)
        self.update_left_detail()
        self.request_terrain_detail()
        self.sync_structures()
        self.refresh()

    def load_terrain(self):
        key = (self.area, self.right.image.size)
        if self.terrain_cache and self.terrain_cache[0] == key:
            self.display_terrain()
            return
        result = queue.Queue()
        self.terrain_job = result
        self.refresh()

        def worker():
            try:
                result.put(terrain_overview(*key))
            except Exception as error:
                result.put(error)

        def finish():
            if self.terrain_job is not result:
                return
            try:
                value = result.get_nowait()
            except queue.Empty:
                self.root.after(100, finish)
                return
            self.terrain_job = None
            if isinstance(value, Exception):
                self.refresh()
                self.left.status.set(f"Terrain unavailable · Generate to retry · {str(value)[:70]}")
                return
            self.terrain_cache = (key, *value)
            self.display_terrain()

        threading.Thread(target=worker, daemon=True).start()
        self.root.after(100, finish)

    def generate(self, event=None):
        if self.loading or not self.points or self.left.image is not None or self.terrain_job is not None:
            return "break"
        if self.layer.get() != "Image corners":
            self.load_terrain()
            return "break"
        self.left.image, self.features = detect_features(self.right.image)
        self.sync_structures()
        if self.right.detail is None:
            self.resize(self.left)
        else:
            self.update_left_detail()
        self.refresh()
        return "break"

    def undo(self):
        if self.points and not self.loading:
            self.points.pop()
            self.points_changed(len(self.points)-1 if self.points else None)

    def refresh(self):
        status = f"{self.area_label}  ·  {len(self.points)} waypoints"
        self.right.status.set(status)
        ready = self.points and self.left.image is None and not self.loading and self.terrain_job is None
        self.generate_button.state(["!disabled" if ready else "disabled"])
        if self.terrain_job is not None:
            status = "Loading terrain elevations…"
        elif self.left.image is None:
            status = "Press Enter to generate." if self.points else "Waiting for a waypoint."
        elif self.layer.get() != "Image corners":
            if self.detail_key and self.detail_terrain is None:
                status = self.detail_terrain_error or "Showing overview terrain · loading detail…"
            else:
                legend = self.detail_terrain[1] if self.detail_terrain else self.terrain_legend
                status = "Mapzen Terrain Tiles · " + legend
        else:
            status = f"Image corners · {len(self.points)} waypoints"
        self.left.status.set(status)
        self.select_row()


if __name__ == "__main__":
    root = tk.Tk()
    Demo(root)
    root.mainloop()
