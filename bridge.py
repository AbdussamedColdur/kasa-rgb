#!/usr/bin/env python3
"""Kasa RGB köprüsü: index.html'i sunar ve ayarları OpenRGB SDK sunucusuna iletir.

Ek paket gerekmez; OpenRGB SDK protokolünü doğrudan konuşur.

Kullanım:
  openrgb --server --server-host 127.0.0.1   # önce OpenRGB sunucusu
  python3 bridge.py                          # sonra köprü
  python3 bridge.py --mock                   # donanım olmadan deneme modu
Tarayıcıda: http://127.0.0.1:8765/
"""
import argparse, colorsys, json, math, os, socket, struct, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
MAP_FILE = os.path.join(HERE, "rgb-map.json")
UI_ZONES = ["front", "rear", "cpu", "ram", "gpu", "strip"]
FPS = 30
SLOW_FPS = 8          # SMBus RAM gibi yavaş cihazlar
IDENT_SECONDS = 4     # "Yak" düğmesinin süresi
TYPES = {0: "motherboard", 1: "dram", 2: "gpu", 3: "cooler", 4: "ledstrip"}


def hsv(h, s, v):
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360, max(0, min(1, s)), max(0, min(1, v)))
    return (round(r * 255), round(g * 255), round(b * 255))


def effect(c, k, t):
    """Sayfadaki önizlemeyle aynı efekt hesabı. k: LED'in bölgedeki sırası (0..1)."""
    fx, b, sp = c.get("fx", "static"), c.get("br", 90) / 100, c.get("sp", 5) / 5
    h, s = c.get("h", 0), c.get("s", 100) / 100
    if fx == "off":
        return (0, 0, 0)
    if fx == "breathe":
        return hsv(h, s, b * (0.12 + 0.88 * (0.5 - 0.5 * math.cos(t * sp * 1.6))))
    if fx == "wave":
        return hsv(k * 360 - t * sp * 90, 1, b)
    if fx == "cycle":
        return hsv(t * sp * 40, 1, b)
    if fx == "comet":
        p = (k - t * sp * 0.35) % 1
        v = (1 - p / 0.35) ** 2 if p < 0.35 else 0
        return hsv(h, s, b * (0.06 + 0.94 * v))
    return hsv(h, s, b)


def zone(name, leds, lo=None, hi=None):
    return {"name": name, "leds": leds, "min": leds if lo is None else lo, "max": leds if hi is None else hi}


# ---------- arka uçlar ----------

class MockBackend:
    """Donanım olmadan denemek için, gerçek anakarta benzeyen sahte cihaz."""
    name = "mock"

    def __init__(self):
        self.devs = [{"name": "X870 GAMING X WIFI7", "type": "motherboard", "slow": False,
                      "zones": [zone("12V RGB Strip", 1)] +
                               [zone(f"ARGB_V2_{i}", 0, 0, 1024) for i in range(1, 5)] +
                               [zone("Motherboard", 7)]}]
        self.frames = [None] * len(self.devs)
        self.writes = [0] * len(self.devs)

    def connect(self):
        return True

    def devices(self):
        return self.devs

    def prepare(self, i):
        pass

    def resize(self, i, j, n):
        self.devs[i]["zones"][j]["leds"] = n

    def write(self, i, colors):
        self.frames[i] = colors
        self.writes[i] += 1


class _Reader:
    def __init__(self, b):
        self.b, self.o = b, 0

    def u(self, f):
        v = struct.unpack_from("<" + f, self.b, self.o)[0]
        self.o += struct.calcsize("<" + f)
        return v

    def s(self):
        n = self.u("H")
        v = self.b[self.o:self.o + n].rstrip(b"\0").decode("utf-8", "replace")
        self.o += n
        return v


class OpenRGBBackend:
    """OpenRGB SDK istemcisi (protokol sürümü 0)."""
    name = "openrgb"
    REQUEST_CONTROLLER_COUNT, REQUEST_CONTROLLER_DATA = 0, 1
    DEVICE_LIST_UPDATED, SET_CLIENT_NAME = 100, 50
    RESIZEZONE, UPDATELEDS, SETCUSTOMMODE = 1000, 1050, 1100

    def __init__(self, host, port):
        self.host, self.port = host, port
        self.sock = None
        self.devs = []

    def _send(self, dev, pid, data=b""):
        self.sock.sendall(b"ORGB" + struct.pack("<III", dev, pid, len(data)) + data)

    def _recvn(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("OpenRGB bağlantıyı kapattı")
            buf += chunk
        return buf

    def _recv(self, want):
        while True:
            magic, dev, pid, n = struct.unpack("<4sIII", self._recvn(16))
            if magic != b"ORGB":
                raise ConnectionError("OpenRGB'den beklenmeyen yanıt")
            data = self._recvn(n)
            if pid == want:
                return data
            # DEVICE_LIST_UPDATED gibi kendiliğinden gelen paketler atlanır

    def _read_device(self, i):
        self._send(i, self.REQUEST_CONTROLLER_DATA)
        r = _Reader(self._recv(self.REQUEST_CONTROLLER_DATA))
        r.u("I")
        t = r.u("i")
        name = r.s()
        for _ in range(4):          # açıklama, sürüm, seri no, konum
            r.s()
        nmodes = r.u("H")
        r.u("i")                    # etkin mod
        modes = []
        for _ in range(nmodes):     # ad, değer, bayraklar, hız/renk sınırları, yön, renk modu, renkler
            modes.append(r.s())
            r.u("i")
            for _ in range(8):
                r.u("I")
            ncol = r.u("H")         # önce oku, sonra atla (r.o += 4*r.u() eski konumu kullanır)
            r.o += 4 * ncol
        zones = []
        for _ in range(r.u("H")):
            zn = r.s(); r.u("i"); lo = r.u("I"); hi = r.u("I"); cnt = r.u("I")
            if r.u("H"):
                h = r.u("I"); w = r.u("I"); r.o += 4 * h * w
            zones.append(zone(zn, cnt, lo, hi))
        typ = TYPES.get(t, str(t))
        return {"name": name, "type": typ, "slow": typ == "dram", "zones": zones, "modes": modes}

    def connect(self):
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=5)
        except OSError:
            raise ConnectionError(f"OpenRGB sunucusu {self.host}:{self.port} adresinde yanıt vermiyor. "
                                  "openrgb --server --server-host 127.0.0.1 ile başlatın.")
        self._send(0, self.SET_CLIENT_NAME, b"Kasa RGB\0")
        self._send(0, self.REQUEST_CONTROLLER_COUNT)
        n = struct.unpack("<I", self._recv(self.REQUEST_CONTROLLER_COUNT))[0]
        self.devs = [self._read_device(i) for i in range(n)]
        return True

    def devices(self):
        return self.devs

    def prepare(self, i):
        self._send(i, self.SETCUSTOMMODE)   # Direct, yoksa Custom/Static moda geçer

    def resize(self, i, j, n):
        self._send(i, self.RESIZEZONE, struct.pack("<ii", j, n))
        self.devs[i] = self._read_device(i)

    def write(self, i, colors):
        n = len(colors)
        body = struct.pack("<IH", 4 + 2 + 4 * n, n) + b"".join(bytes((r, g, b, 0)) for r, g, b in colors)
        self._send(i, self.UPDATELEDS, body)


# ---------- köprü ----------

class Bridge:
    def __init__(self, backend):
        self.be = backend
        self.lock = threading.RLock()
        self.state = None
        self.map, self.sizes = self._load()
        self.connected = False
        self.error = None
        self.last = {}
        self.next_at = {}
        self.prepared = set()
        self.ident = None   # (anahtar, bitiş zamanı)

    def _load(self):
        try:
            with open(MAP_FILE, encoding="utf-8") as f:
                m = json.load(f)
        except (OSError, ValueError):
            return {}, {}
        if not isinstance(m, dict):
            return {}, {}
        if "map" not in m and "sizes" not in m:      # eski düz biçim
            m = {"map": m, "sizes": {}}
        mp = {k: v for k, v in (m.get("map") or {}).items() if v in UI_ZONES}
        sz = {k: int(v) for k, v in (m.get("sizes") or {}).items() if isinstance(v, int) and v >= 0}
        return mp, sz

    def _save(self):
        tmp = MAP_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"map": self.map, "sizes": self.sizes}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, MAP_FILE)

    def _find(self, key):
        for i, d in enumerate(self.be.devices()):
            for j, z in enumerate(d["zones"]):
                if f'{d["name"]}|{z["name"]}' == key:
                    return i, j, z
        return None

    def save_map(self, m):
        if not isinstance(m, dict):
            raise ValueError("map bir nesne olmalı")
        with self.lock:
            self.map = {str(k): v for k, v in m.items() if v in UI_ZONES}
            self._save()
            self.last.clear()

    def resize(self, key, n):
        if not isinstance(n, int) or isinstance(n, bool):
            raise ValueError("LED sayısı tam sayı olmalı")
        with self.lock:
            if not self.connected:
                raise ValueError("OpenRGB'ye bağlı değil")
            f = self._find(key)
            if not f:
                raise ValueError("bölge bulunamadı")
            i, j, z = f
            if not z["min"] <= n <= z["max"]:
                raise ValueError(f'LED sayısı {z["min"]} ile {z["max"]} arasında olmalı')
            if z["min"] == z["max"]:
                raise ValueError("bu bölgenin boyutu değiştirilemez")
            try:
                self.be.resize(i, j, n)
            except OSError as e:
                self.connected, self.error = False, f"Boyut değiştirilemedi: {e}"
                raise ValueError(self.error)
            self.sizes[key] = n
            self._save()
            self.last.pop(i, None)

    def identify(self, key):
        with self.lock:
            if not self.connected or not self._find(key):
                raise ValueError("bölge bulunamadı")
            self.ident = (key, time.monotonic() + IDENT_SECONDS)

    def connect(self):
        with self.lock:
            try:
                self.be.connect()
                # kaydedilmiş ARGB boyutlarını yeniden uygula
                for key, n in self.sizes.items():
                    f = self._find(key)
                    if f and f[2]["leds"] != n and f[2]["min"] <= n <= f[2]["max"] and f[2]["min"] != f[2]["max"]:
                        self.be.resize(f[0], f[1], n)
                self.connected, self.error = True, None
            except Exception as e:  # döngü 5 sn sonra yeniden dener
                self.connected, self.error = False, str(e) or type(e).__name__
            self.last.clear()
            self.prepared.clear()

    def status(self):
        with self.lock:
            devs = [{"id": i, "name": d["name"], "type": d["type"],
                     "zones": [{"id": j, **z} for j, z in enumerate(d["zones"])]}
                    for i, d in enumerate(self.be.devices())] if self.connected else []
            return {"backend": self.be.name, "connected": self.connected, "error": self.error,
                    "devices": devs, "map": self.map, "hasState": self.state is not None}

    def set_state(self, z):
        if not isinstance(z, dict):
            raise ValueError("z bir nesne olmalı")
        with self.lock:
            self.state = {k: v for k, v in z.items() if k in UI_ZONES and isinstance(v, dict)}

    def frame(self, t):
        now = time.monotonic()
        with self.lock:
            if not self.connected:
                return
            devs = self.be.devices()
            size = lambda i: sum(z["leds"] for z in devs[i]["zones"])
            offset = lambda i, j: sum(z["leds"] for z in devs[i]["zones"][:j])
            frames = {}
            if self.state:
                # Bir arayüz bölgesine bağlı tüm LED'ler sırayla dizilir; dalga bölge boyunca akar.
                groups = {}
                for i, d in enumerate(devs):
                    for j, z in enumerate(d["zones"]):
                        ui = self.map.get(f'{d["name"]}|{z["name"]}')
                        if ui and z["leds"]:
                            groups.setdefault(ui, []).append((i, j, z["leds"]))
                for ui, parts in groups.items():
                    c = self.state.get(ui)
                    if not c:
                        continue
                    total = sum(p[2] for p in parts)
                    n = 0
                    for i, j, cnt in parts:
                        fr = frames.setdefault(i, [None] * size(i))
                        off = offset(i, j)
                        for L in range(cnt):
                            fr[off + L] = effect(c, n / total, t)
                            n += 1
            if self.ident:
                key, until = self.ident
                f = self._find(key)
                if now > until or not f:
                    self.ident = None
                else:
                    i, j, z = f
                    fr = frames.setdefault(i, [None] * size(i))
                    col = (255, 255, 255) if int(now * 4) % 2 == 0 else (0, 0, 0)
                    off = offset(i, j)
                    for L in range(z["leds"]):
                        fr[off + L] = col
            for i, fr in frames.items():
                if now < self.next_at.get(i, 0):
                    continue
                fr = [x if x is not None else (0, 0, 0) for x in fr]
                if self.last.get(i) == fr:
                    continue
                try:
                    if i not in self.prepared:
                        self.be.prepare(i)
                        self.prepared.add(i)
                    self.be.write(i, fr)
                    self.last[i] = fr
                    self.next_at[i] = now + 1 / (SLOW_FPS if devs[i]["slow"] else FPS)
                except OSError as e:
                    self.connected, self.error = False, f"OpenRGB bağlantısı koptu: {e}"
                    return

    def loop(self):
        t0 = time.monotonic()
        retry = 0
        while True:
            if not self.connected and time.monotonic() > retry:
                self.connect()
                retry = time.monotonic() + 5
            try:
                self.frame(time.monotonic() - t0)
            except Exception as e:  # döngü hiçbir hatada durmamalı
                with self.lock:
                    self.connected, self.error = False, f"Beklenmeyen hata: {e}"
            time.sleep(1 / FPS)


def make_handler(bridge):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, obj, code=200):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 1_000_000:
                raise ValueError("istek çok büyük")
            return json.loads(self.rfile.read(n) or b"{}")

        def do_GET(self):
            p = self.path.split("?")[0]
            if p in ("/", "/index.html"):
                with open(os.path.join(HERE, "index.html"), "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            elif p == "/api/status":
                self._json(bridge.status())
            else:
                self._json({"error": "bulunamadı"}, 404)

        def do_POST(self):
            # Başka sitelerin bu yerel sunucuya istek atmasını engelle.
            origin = self.headers.get("Origin")
            if origin and origin != f"http://{self.headers.get('Host')}":
                return self._json({"error": "izin yok"}, 403)
            if "application/json" not in (self.headers.get("Content-Type") or ""):
                return self._json({"error": "JSON bekleniyor"}, 415)
            p = self.path.split("?")[0]
            try:
                data = self._body()
                if not isinstance(data, dict):
                    raise ValueError("gövde bir nesne olmalı")
                if p == "/api/state":
                    bridge.set_state(data.get("z") or {})
                elif p == "/api/map":
                    bridge.save_map(data.get("map") or {})
                elif p == "/api/resize":
                    bridge.resize(str(data.get("key")), data.get("leds"))
                elif p == "/api/identify":
                    bridge.identify(str(data.get("key")))
                elif p == "/api/reconnect":
                    bridge.connect()
                    return self._json(bridge.status())
                else:
                    return self._json({"error": "bulunamadı"}, 404)
                self._json({"ok": True})
            except ValueError as e:
                self._json({"error": str(e)}, 400)
    return H


def main():
    ap = argparse.ArgumentParser(description="Kasa RGB köprüsü")
    ap.add_argument("--mock", action="store_true", help="sahte cihazlarla çalış")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--openrgb-host", default="127.0.0.1")
    ap.add_argument("--openrgb-port", type=int, default=6742)
    a = ap.parse_args()
    be = MockBackend() if a.mock else OpenRGBBackend(a.openrgb_host, a.openrgb_port)
    br = Bridge(be)
    threading.Thread(target=br.loop, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(br))
    mode = "deneme modu" if a.mock else f"OpenRGB {a.openrgb_host}:{a.openrgb_port}"
    print(f"Kasa RGB hazır: http://127.0.0.1:{a.port}/  ({mode})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
