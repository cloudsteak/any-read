"""Document metadata. Everything is keyed by tenant: tenants/<tenant>/documents/<id>.

There is no method that reads across tenants, so a missing tenant argument is a type error,
not a data leak.
"""

from __future__ import annotations

import threading
from typing import Any, Protocol


class Store(Protocol):
    def create_document(self, tenant: str, doc: dict[str, Any]) -> None: ...
    def get_document(self, tenant: str, doc_id: str) -> dict[str, Any] | None: ...
    def list_documents(self, tenant: str) -> list[dict[str, Any]]: ...
    def delete_document(self, tenant: str, doc_id: str) -> None: ...
    def set_progress(self, tenant: str, doc_id: str, progress: dict[str, Any]) -> None: ...
    def get_usage(self, tenant: str, day: str) -> int: ...
    def reserve_chars(self, tenant: str, day: str, chars: int, limit: int) -> bool: ...
    def release_chars(self, tenant: str, day: str, chars: int) -> None: ...
    def get_glossary(self, tenant: str) -> dict[str, str]: ...
    def set_glossary(self, tenant: str, glossary: dict[str, str]) -> None: ...
    def set_voice(self, tenant: str, doc_id: str, voice: str) -> None: ...


class MemoryStore:
    def __init__(self) -> None:
        self._docs: dict[str, dict[str, dict[str, Any]]] = {}
        self._usage: dict[tuple[str, str], int] = {}
        self._glossary: dict[str, dict[str, str]] = {}
        self._lock = threading.Lock()

    def create_document(self, tenant, doc):
        with self._lock:
            self._docs.setdefault(tenant, {})[doc["id"]] = dict(doc)

    def get_document(self, tenant, doc_id):
        with self._lock:
            doc = self._docs.get(tenant, {}).get(doc_id)
            return None if doc is None else _copy(doc)

    def list_documents(self, tenant):
        with self._lock:
            return [_copy(d) for d in self._docs.get(tenant, {}).values()]

    def delete_document(self, tenant, doc_id):
        with self._lock:
            self._docs.get(tenant, {}).pop(doc_id, None)

    def set_progress(self, tenant, doc_id, progress):
        with self._lock:
            doc = self._docs.get(tenant, {}).get(doc_id)
            if doc is not None:
                doc["progress"] = dict(progress)

    def get_usage(self, tenant, day):
        with self._lock:
            return self._usage.get((tenant, day), 0)

    def reserve_chars(self, tenant, day, chars, limit):
        with self._lock:
            used = self._usage.get((tenant, day), 0)
            if used + chars > limit:
                return False
            self._usage[(tenant, day)] = used + chars
            return True

    def release_chars(self, tenant, day, chars):
        with self._lock:
            key = (tenant, day)
            self._usage[key] = max(0, self._usage.get(key, 0) - chars)

    def get_glossary(self, tenant):
        with self._lock:
            return dict(self._glossary.get(tenant, {}))

    def set_glossary(self, tenant, glossary):
        with self._lock:
            self._glossary[tenant] = dict(glossary)

    def set_voice(self, tenant, doc_id, voice):
        with self._lock:
            doc = self._docs.get(tenant, {}).get(doc_id)
            if doc is not None:
                doc["voice"] = voice


def _copy(doc: dict[str, Any]) -> dict[str, Any]:
    out = dict(doc)
    if isinstance(out.get("progress"), dict):
        out["progress"] = dict(out["progress"])
    return out


class FirestoreStore:
    def __init__(self, project_id: str, database: str) -> None:
        from google.cloud import firestore

        self._fs = firestore
        self._client = firestore.Client(project=project_id or None, database=database)

    def _docs(self, tenant: str):
        return self._client.collection("tenants").document(tenant).collection("documents")

    def _usage_ref(self, tenant: str, day: str):
        return self._client.collection("tenants").document(tenant).collection("usage").document(day)

    def create_document(self, tenant, doc):
        self._docs(tenant).document(doc["id"]).set(doc)

    def get_document(self, tenant, doc_id):
        snap = self._docs(tenant).document(doc_id).get()
        return snap.to_dict() if snap.exists else None

    def list_documents(self, tenant):
        return [s.to_dict() for s in self._docs(tenant).stream()]

    def delete_document(self, tenant, doc_id):
        self._docs(tenant).document(doc_id).delete()

    def set_progress(self, tenant, doc_id, progress):
        self._docs(tenant).document(doc_id).update({"progress": progress})

    def get_usage(self, tenant, day):
        snap = self._usage_ref(tenant, day).get()
        return int((snap.to_dict() or {}).get("chars", 0)) if snap.exists else 0

    def reserve_chars(self, tenant, day, chars, limit):
        ref = self._usage_ref(tenant, day)
        fs = self._fs

        @fs.transactional
        def txn(transaction):
            snap = ref.get(transaction=transaction)
            used = int((snap.to_dict() or {}).get("chars", 0)) if snap.exists else 0
            if used + chars > limit:
                return False
            transaction.set(ref, {"chars": used + chars})
            return True

        return txn(self._client.transaction())

    def release_chars(self, tenant, day, chars):
        self._usage_ref(tenant, day).set({"chars": self._fs.Increment(-chars)}, merge=True)

    def _glossary_ref(self, tenant: str):
        return self._client.collection("tenants").document(tenant).collection("settings").document("glossary")

    def get_glossary(self, tenant):
        snap = self._glossary_ref(tenant).get()
        return dict((snap.to_dict() or {}).get("entries", {})) if snap.exists else {}

    def set_glossary(self, tenant, glossary):
        self._glossary_ref(tenant).set({"entries": glossary})

    def set_voice(self, tenant, doc_id, voice):
        self._docs(tenant).document(doc_id).update({"voice": voice})
