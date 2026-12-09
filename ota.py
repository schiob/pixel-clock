"""
Actualización OTA: descarga archivos desde una URL (p.ej. raw.githubusercontent.com)
según un manifest.json y los escribe en CIRCUITPY.

manifest.json (lo genera tools/make_manifest.py):
    {"files": {"app.py": {"v": "<hash>", "size": 1234}, ...}}

Solo se descargan los archivos cuyo hash cambió respecto a la última
actualización (guardada en /ota_state.json). Primero se descarga todo a
archivos temporales y solo se reemplazan los originales si todo salió bien.
"""
import gc
import json
import os

import storage

STATE_FILE = "/ota_state.json"
TMP_SUFFIX = ".otanew"
CHUNK_SIZE = 1024


def is_writable():
    """False si estamos en modo dev (la PC tiene el disco)."""
    return not storage.getmount("/").readonly


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"ref": None, "files": {}}


def _exists(path):
    try:
        os.stat(path)
        return True
    except OSError:
        return False


def _replace(src, dst):
    if _exists(dst):
        os.remove(dst)
    os.rename(src, dst)


def _make_parent_dirs(path):
    current = ""
    for part in path.strip("/").split("/")[:-1]:
        current += "/" + part
        if not _exists(current):
            os.mkdir(current)


def _save_state(state):
    tmp = STATE_FILE + TMP_SUFFIX
    with open(tmp, "w") as f:
        json.dump(state, f)
    _replace(tmp, STATE_FILE)


def _get_json(requests, url):
    response = requests.get(url)
    try:
        if response.status_code != 200:
            raise RuntimeError("HTTP %d en %s" % (response.status_code, url))
        return response.json()
    finally:
        response.close()


def _download(requests, url, dest):
    response = requests.get(url, stream=True)
    try:
        if response.status_code != 200:
            raise RuntimeError("HTTP %d en %s" % (response.status_code, url))
        written = 0
        with open(dest, "wb") as f:
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                f.write(chunk)
                written += len(chunk)
        return written
    finally:
        response.close()


def update(requests, base_url, ref, force=False, log=print, on_start=None):
    """
    Descarga los archivos que cambiaron en `ref` (rama o SHA de commit).
    Devuelve la lista de archivos actualizados (vacía si ya estaba al día).
    `on_start` se llama justo antes de empezar a descargar (si hay algo que bajar).
    """
    base = base_url.format(ref=ref)
    manifest = _get_json(requests, base + "manifest.json")
    files = manifest["files"]
    state = load_state()

    todo = [
        path for path, meta in files.items()
        if force or state["files"].get(path) != meta["v"] or not _exists("/" + path)
    ]
    if not todo:
        log("OTA: ya está al día (%s)" % ref)
        return []

    if on_start:
        on_start(todo)

    try:
        for i, path in enumerate(todo):
            gc.collect()
            log("OTA: descargando %s (%d/%d)" % (path, i + 1, len(todo)))
            dest = "/" + path
            _make_parent_dirs(dest)
            size = _download(requests, base + path, dest + TMP_SUFFIX)
            if size != files[path]["size"]:
                raise RuntimeError(
                    "%s incompleto: %d de %d bytes" % (path, size, files[path]["size"]))
    except Exception:
        for path in todo:
            tmp = "/" + path + TMP_SUFFIX
            if _exists(tmp):
                os.remove(tmp)
        raise

    for path in todo:
        _replace("/" + path + TMP_SUFFIX, "/" + path)
        state["files"][path] = files[path]["v"]
    state["ref"] = ref
    _save_state(state)
    if hasattr(os, "sync"):
        os.sync()
    log("OTA: %d archivo(s) actualizado(s) a %s" % (len(todo), ref))
    return todo
