"""Measurements between user-marked positions on the WGS 84 ellipsoid."""
import math
import tkinter as tk
from tkinter import ttk


def measure_leg(start, end):
    """Vincenty's inverse for the local map extent (at most 100 km wide)."""
    lat1, lon1 = start
    lat2, lon2 = end
    flattening = 1 / 298.257223563
    major = 6378137.0
    minor = major * (1 - flattening)
    delta = math.radians(math.remainder(lon2 - lon1, 360))
    if lat1 == lat2 and delta == 0:
        return 0.0, None
    u1, u2 = (math.atan((1-flattening) * math.tan(math.radians(lat))) for lat in (lat1, lat2))
    s1, c1, s2, c2 = math.sin(u1), math.cos(u1), math.sin(u2), math.cos(u2)
    lam = delta
    for _ in range(32):
        east = c2 * math.sin(lam)
        north = c1*s2 - s1*c2*math.cos(lam)
        sin_sigma = math.hypot(east, north)
        cos_sigma = s1*s2 + c1*c2*math.cos(lam)
        sigma = math.atan2(sin_sigma, cos_sigma)
        sin_alpha = c1 * east / sin_sigma
        cos2_alpha = max(0.0, 1 - sin_alpha**2)
        midpoint = cos_sigma - 2*s1*s2/cos2_alpha if cos2_alpha > 1e-15 else 0.0
        coeff = flattening*cos2_alpha*(4 + flattening*(4 - 3*cos2_alpha))/16
        correction = midpoint + coeff*cos_sigma*(2*midpoint**2 - 1)
        updated = delta + (1-coeff)*flattening*sin_alpha*(sigma + coeff*sin_sigma*correction)
        if abs(updated-lam) < 1e-14:
            break
        lam = updated
    else:
        raise ValueError("Could not measure this map segment.")
    u_sq = cos2_alpha*(major**2-minor**2)/minor**2
    a = 1 + u_sq/16384*(4096 + u_sq*(-768 + u_sq*(320 - 175*u_sq)))
    b = u_sq/1024*(256 + u_sq*(-128 + u_sq*(74 - 47*u_sq)))
    adjustment = b*sin_sigma*(midpoint + b/4*(
        cos_sigma*(2*midpoint**2 - 1) - b/6*midpoint*(4*sin_sigma**2-3)*(4*midpoint**2-3)))
    return minor*a*(sigma-adjustment), math.degrees(math.atan2(east, north)) % 360


COMPASS = "N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW".split()


def length_text(metres):
    return f"{metres:,.1f} m" if metres < 1000 else f"{metres/1000:,.3f} km"


class RouteConsole:
    def __init__(self, parent, on_select, on_action):
        self.frame = ttk.Frame(parent, padding=(12, 3))
        header = ttk.Frame(self.frame)
        header.pack(fill="x", pady=(0, 5))
        ttk.Label(header, text="Route console", font=("Segoe UI", 13, "bold")).pack(side="left")
        self.total = tk.StringVar(value="0 waypoints  ·  Total 0 m")
        ttk.Label(header, textvariable=self.total, foreground="#116756",
                  font=("Segoe UI", 11, "bold"), padding=(16, 0)).pack(side="left")
        self.buttons = {}
        for name in ("Remove", "Move down", "Move up", "Edit"):
            button = ttk.Button(header, text=name, command=lambda action=name: on_action(action))
            button.pack(side="right", padx=2)
            button.state(["disabled"])
            self.buttons[name] = button

        labels = ("Point", "Latitude", "Longitude", "From", "Distance", "Initial bearing (true)", "Cumulative")
        widths = (55, 105, 105, 55, 90, 145, 100)
        self.table = ttk.Treeview(self.frame, columns=labels, show="headings", selectmode="browse", height=2)
        for label, width in zip(labels, widths):
            self.table.heading(label, text=label, anchor="w")
            self.table.column(label, width=width, minwidth=45, anchor="w")
        scrollbar = ttk.Scrollbar(self.frame, orient="vertical", command=self.table.yview)
        scrollbar.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(fill="both", expand=True)
        self.table.tag_configure("alternate", background="#edf4f3")
        self.table.bind("<<TreeviewSelect>>", lambda event: on_select())

    def selected(self):
        ids = self.table.selection()
        return int(ids[0]) if ids else None

    def controls(self, count, loading):
        idx = self.selected()
        enabled = idx is not None and 0 <= idx < count and not loading
        for action, button in self.buttons.items():
            allowed = enabled and (action != "Move up" or idx > 0) and (action != "Move down" or idx+1 < count)
            button.state(["!disabled" if allowed else "disabled"])

    def populate(self, coordinates, selected):
        self.table.delete(*self.table.get_children())
        total = 0.0
        for idx, (lat, lon) in enumerate(coordinates):
            metres, bearing = measure_leg(coordinates[idx-1], (lat, lon)) if idx else (0.0, None)
            total += metres
            direction = "—"
            if bearing is not None:
                direction = f"{round(bearing, 1) % 360:05.1f}°  {COMPASS[int((bearing+11.25)//22.5)%16]}"
            values = (f"W{idx+1}", f"{lat:.6f}", f"{lon:.6f}", f"W{idx}" if idx else "Start",
                      length_text(metres) if idx else "—", direction, length_text(total))
            self.table.insert("", "end", iid=str(idx), values=values, tags=("alternate",) if idx%2 else ())
        self.total.set(f"{len(coordinates)} waypoints  ·  Total {length_text(total)}")
        if selected is not None and coordinates:
            iid = str(min(selected, len(coordinates)-1))
            self.table.selection_set(iid)
            self.table.see(iid)
