"""Opt-in local output capture for trusted commands. Never publish these bytes."""
import os
import subprocess
import threading


class FailureLogs:
    def __init__(self, folder, limit, total):
        folder.mkdir(mode=0o700)
        self.folder = folder
        self.limit = limit
        self.remaining = total
        self.saved = self.truncated = self.omitted = 0

    def run(self, command, label, *, timeout=None, **options):
        # Drain even after reaching the cap so a verbose child cannot block.
        # Keep successful output off disk, including temporary files.
        cap = min(self.limit, self.remaining)
        prefix = bytearray()
        truncated = False
        errors = []

        def drain(stream):
            nonlocal truncated
            try:
                with stream:
                    while True:
                        chunk = stream.read(65536)
                        if not chunk:
                            return
                        room = cap - len(prefix)
                        prefix.extend(chunk[:room])
                        truncated |= len(chunk) > room
            except OSError as error:
                errors.append(error)

        child = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 bufsize=0, **options)
        reader = threading.Thread(target=drain, args=(child.stdout,), daemon=True)
        try:
            reader.start()
            try:
                status = child.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                status = None
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
        reader.join(timeout=2)
        if reader.is_alive() or errors:
            raise OSError("unable to finish local capture, check inherited output handles")
        if status != 0:
            if not cap or self.saved >= 1000:
                self.omitted += 1
            else:
                path = self.folder / (label + ".log")
                with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY |
                                       getattr(os, "O_BINARY", 0), 0o600), "wb") as output:
                    output.write(prefix)
                self.saved += 1
                self.remaining -= len(prefix)
                self.truncated += int(truncated)
        return status

    def summary(self):
        return (f"Private failure logs: {self.saved} saved, {self.truncated} truncated, "
                f"{self.omitted} omitted. Review locally before sharing.")
