"""Durable SQLite-backed registry for validated UDAS Integration Packages."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
import threading
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .codec import ProtocolError
from .integration_package import IntegrationPackage, PackageRegistry


class PersistentPackageRegistry(PackageRegistry):
    """Persist immutable UIP archives and explicit active-version selections.

    Package versions coexist. Installing a newer version never activates it;
    callers must evaluate compatibility and call activate() explicitly.
    """

    def __init__(self, storage_dir, *, allow_unsigned=False):
        self.storage_dir = Path(storage_dir).expanduser().resolve()
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.archive_dir = self.storage_dir / "packages"
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        self.database_path = self.storage_dir / "registry.sqlite3"
        self._lock = threading.RLock()
        self._active = {}
        super().__init__(allow_unsigned=allow_unsigned)
        self._initialize_database()
        self._restore()

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=15)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _initialize_database(self):
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS packages (
                    package_id TEXT NOT NULL,
                    package_version TEXT NOT NULL,
                    archive_sha256 TEXT NOT NULL,
                    archive_path TEXT NOT NULL UNIQUE,
                    trust_status TEXT NOT NULL,
                    installed_at TEXT NOT NULL,
                    PRIMARY KEY(package_id, package_version)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS active_packages (
                    package_id TEXT PRIMARY KEY,
                    package_version TEXT NOT NULL,
                    FOREIGN KEY(package_id, package_version)
                      REFERENCES packages(package_id, package_version)
                      ON DELETE RESTRICT
                )
            """)

    @staticmethod
    def _serialize(package):
        from io import BytesIO
        output = BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                "manifest.json",
                json.dumps(package.manifest, ensure_ascii=False, sort_keys=True,
                           separators=(",", ":")).encode("utf-8"),
            )
            for name, payload in sorted(package.artifacts.items()):
                archive.writestr(name, payload)
        return output.getvalue()

    def _restore(self):
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT package_id, package_version, archive_sha256, archive_path, trust_status "
                "FROM packages ORDER BY package_id, package_version"
            ).fetchall()
            active = db.execute(
                "SELECT package_id, package_version FROM active_packages"
            ).fetchall()
        for package_id, version, expected_hash, relative_path, trust_status in rows:
            archive_path = (self.storage_dir / relative_path).resolve()
            if self.archive_dir not in archive_path.parents:
                raise ProtocolError("registry database contains an unsafe archive path")
            try:
                payload = archive_path.read_bytes()
            except OSError as exc:
                raise ProtocolError(f"installed UIP archive is missing: {package_id}@{version}") from exc
            if hashlib.sha256(payload).hexdigest() != expected_hash:
                raise ProtocolError(f"installed UIP archive hash mismatch: {package_id}@{version}")
            package = IntegrationPackage.from_file(
                archive_path, allow_unsigned=self.allow_unsigned
            )
            if (package.package_id, package.package_version) != (package_id, version):
                raise ProtocolError("registry metadata does not match UIP manifest")
            if package.trust_status != trust_status:
                raise ProtocolError("registry trust metadata does not match UIP manifest")
            self._packages[(package_id, version)] = package
        for package_id, version in active:
            if (package_id, version) not in self._packages:
                raise ProtocolError(f"active UIP version is not installed: {package_id}@{version}")
            self._active[package_id] = version

    def _remove_archive_if_unreferenced(self, archive_path, relative_path):
        if not archive_path.exists():
            return
        with self._connect() as db:
            referenced = db.execute(
                "SELECT 1 FROM packages WHERE archive_path=? LIMIT 1",
                (relative_path,),
            ).fetchone()
        if not referenced:
            archive_path.unlink(missing_ok=True)

    def install(self, package: IntegrationPackage):
        if not isinstance(package, IntegrationPackage):
            raise ProtocolError("install requires a validated IntegrationPackage")
        package.assert_validated()
        if package.trust_status == "UNSIGNED" and not self.allow_unsigned:
            raise ProtocolError("PackageRegistry trust policy rejects unsigned packages")
        key = (package.package_id, package.package_version)
        with self._lock:
            if key in self._packages:
                raise ProtocolError(f"UIP package already installed: {key[0]}@{key[1]}")
            payload = self._serialize(package)
            digest = hashlib.sha256(payload).hexdigest()
            archive_name = f"{digest}.uip"
            archive_path = self.archive_dir / archive_name
            relative_path = str(Path("packages") / archive_name)
            created = False
            if not archive_path.exists():
                fd, temporary = tempfile.mkstemp(prefix=".uip-", dir=self.archive_dir)
                try:
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(payload)
                        handle.flush()
                        os.fsync(handle.fileno())
                    os.replace(temporary, archive_path)
                    created = True
                finally:
                    if os.path.exists(temporary):
                        os.unlink(temporary)
            try:
                validated_package = IntegrationPackage.from_file(
                    archive_path, allow_unsigned=self.allow_unsigned
                )
                if (validated_package.package_id, validated_package.package_version) != key:
                    raise ProtocolError("serialized UIP identity changed during registry install")
                if validated_package.trust_status != package.trust_status:
                    raise ProtocolError("serialized UIP trust status changed during registry install")
                with self._connect() as db:
                    db.execute(
                        "INSERT INTO packages VALUES (?, ?, ?, ?, ?, ?)",
                        (*key, digest, relative_path, package.trust_status,
                         datetime.now(timezone.utc).isoformat()),
                    )
            except sqlite3.IntegrityError as exc:
                if created:
                    self._remove_archive_if_unreferenced(archive_path, relative_path)
                raise ProtocolError(f"UIP package already installed: {key[0]}@{key[1]}") from exc
            except Exception:
                if created:
                    self._remove_archive_if_unreferenced(archive_path, relative_path)
                raise
            self._packages[key] = validated_package
            return validated_package

    def list_installed(self, package_id=None):
        with self._lock:
            packages = list(self._packages.values())
            if package_id is not None:
                packages = [item for item in packages if item.package_id == package_id]
            return sorted(packages, key=lambda item: (item.package_id, item.package_version))

    def activate(self, package_id, package_version):
        with self._lock:
            package = self.get(package_id, package_version)
            with self._connect() as db:
                db.execute(
                    "INSERT INTO active_packages(package_id, package_version) VALUES (?, ?) "
                    "ON CONFLICT(package_id) DO UPDATE SET package_version=excluded.package_version",
                    (package_id, package_version),
                )
            self._active[package_id] = package_version
            return package

    def get_active(self, package_id):
        with self._lock:
            version = self._active.get(package_id)
            if version is None:
                raise ProtocolError(f"no active UIP version for package {package_id}")
            return self.get(package_id, version)

    def rollback(self, package_id, target_version):
        """Explicitly reactivate an installed prior version."""
        return self.activate(package_id, target_version)

    def uninstall(self, package_id, package_version):
        key = (package_id, package_version)
        with self._lock:
            package = self.get(*key)
            if self._active.get(package_id) == package_version:
                raise ProtocolError(
                    "cannot uninstall the active UIP version; activate another version first"
                )
            with self._connect() as db:
                db.execute(
                    "DELETE FROM packages WHERE package_id=? AND package_version=?", key
                )
            del self._packages[key]
            # Content-addressed archives may be shared; leave orphan cleanup to maintenance.
            return package
