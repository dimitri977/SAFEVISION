# ============================================================
#  SafeVision — core/camera_manager.py
# ============================================================
import cv2, json, threading, time

with open("config.json", "r", encoding="utf-8") as f:
    CONFIG = json.load(f)


BACKENDS = {
    "DSHOW": cv2.CAP_DSHOW,
    "MSMF":  cv2.CAP_MSMF,
    "ANY":   cv2.CAP_ANY,
}


class Camera:
    def __init__(self, id, nom, url, zone, backend="ANY"):
        self.id             = id
        self.backend        = BACKENDS.get(str(backend).upper(), cv2.CAP_ANY)
        self.nom            = nom
        self.url            = url
        self.zone           = zone
        self.actif          = False
        self.capture        = None
        self.frame_courante = None
        self._thread        = None
        self._stop          = False
        self._fps           = 0.0
        self._frame_count   = 0
        self._last_fps_time = time.time()

    def demarrer(self):
        try:
            # Index numérique (webcam USB / Lien avec Windows / Camo) ou URL RTSP
            source = int(self.url) if str(self.url).isdigit() else self.url
            if isinstance(source, int):
                self.capture = cv2.VideoCapture(source, self.backend)
                if not self.capture.isOpened():          # repli sur auto
                    self.capture = cv2.VideoCapture(source)
            else:
                self.capture = cv2.VideoCapture(source)

            if not self.capture.isOpened():
                print(f"❌ Caméra {self.nom} inaccessible ({self.url})")
                return False
            self.actif = True
            self._stop = False
            self._thread = threading.Thread(target=self._capturer, daemon=True)
            self._thread.start()
            print(f"✅ Caméra {self.nom} démarrée")
            return True
        except Exception as e:
            print(f"❌ Erreur {self.nom} : {e}")
            return False

    def _capturer(self):
        while not self._stop and self.capture.isOpened():
            ret, frame = self.capture.read()
            if not ret:
                time.sleep(0.01)   # évite de saturer un cœur CPU
                continue
            self.frame_courante = frame
            self._frame_count += 1
            now = time.time()
            elapsed = now - self._last_fps_time
            if elapsed >= 1.0:
                self._fps = self._frame_count / elapsed
                self._frame_count = 0
                self._last_fps_time = now

    def get_frame(self):
        return self.frame_courante

    def get_fps(self):
        return self._fps

    def arreter(self):
        self._stop = True
        self.actif = False
        if self.capture:
            self.capture.release()
        print(f"⛔ Caméra {self.nom} arrêtée")


class CameraManager:
    def __init__(self):
        self.cameras = {}
        self._charger_cameras()

    def _charger_cameras(self):
        for cam_cfg in CONFIG["cameras"]:
            cam = Camera(
                id=cam_cfg["id"], nom=cam_cfg["nom"],
                url=cam_cfg["url"], zone=cam_cfg["zone"],
                backend=cam_cfg.get("backend", "ANY"),
            )
            self.cameras[cam_cfg["id"]] = cam

    def demarrer_toutes(self):
        for cam in self.cameras.values():
            cam.demarrer()

    def arreter_toutes(self):
        for cam in self.cameras.values():
            cam.arreter()

    def get_frame(self, camera_id):
        cam = self.cameras.get(camera_id)
        return cam.get_frame() if cam else None

    def get_fps(self, camera_id):
        cam = self.cameras.get(camera_id)
        return cam.get_fps() if cam else 0.0

    def get_zone(self, camera_id):
        cam = self.cameras.get(camera_id)
        return cam.zone if cam else "entree"

    def is_active(self, camera_id):
        cam = self.cameras.get(camera_id)
        return cam.actif if cam else False

    def get_toutes_cameras(self):
        return list(self.cameras.values())

    def get_ids(self):
        return list(self.cameras.keys())