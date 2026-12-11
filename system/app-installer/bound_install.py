"""Root transaction admission/state machine. No model output has authority."""
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
import secrets
import threading
import time

NAME = re.compile(r'[a-z0-9][a-z0-9@+_.-]{0,63}', re.ASCII)
HEX = re.compile(r'[0-9a-f]{64}', re.ASCII)
LEASE = 120

class Refusal(ValueError):
    pass

@dataclass
class Pending:
    peer: str
    uid: int
    identity: str
    digest: str
    plan: dict
    engine: object
    deadline: float
    state: str = 'prepared'
    session: object = None

class Coordinator:
    def __init__(self, engine_factory, session_live, peer_live, audit, clock=time.monotonic, on_abort=None):
        self.factory = engine_factory
        self.session_live = session_live
        self.peer_live = peer_live
        self.audit = audit
        self.clock = clock
        self.on_abort = on_abort or (lambda _record: None)
        self.pending = None
        self.lock = threading.RLock()
        self.attempts = []
        self.last = {}

    def prepare(self, peer, uid, name, operation="install"):
        if operation not in {"install","remove"}:
            raise Refusal("invalid_operation")
        if uid != 1000 or not isinstance(peer, str) or not peer.startswith(':'):
            raise Refusal('caller_not_allowed')
        if not isinstance(name, str) or not NAME.fullmatch(name) or name == 'install':
            raise Refusal('invalid_package_name')
        with self.lock:
            self.expire()
            session = self.session_live(uid)
            if not session or not self.peer_live(peer, uid):
                raise Refusal('desktop_not_active')
            if self.pending:
                raise Refusal('package_manager_busy')
            now = self.clock()
            self.attempts = [t for t in self.attempts if now - t < 60]
            if len(self.attempts) >= 3:
                raise Refusal('rate_limited')
            self.attempts.append(now)
            engine = self.factory(name) if operation == "install" else self.factory(name, operation)
            try:
                reply = engine.prepared()
                plan, digest = validate_reply(reply, name, operation)
                record = Pending(peer, uid, secrets.token_hex(16), digest, plan, engine, now + LEASE)
                record.session = session
                self.audit('prepared', record, False)
                self.pending = record
                return {'id': record.identity, 'digest': digest, 'plan': plan, 'expires_in_seconds': max(0, int(record.deadline - self.clock()))}
            except Exception:
                engine.abort()
                raise

    def authorize(self, peer, identity, digest):
        with self.lock:
            self.expire()
            r = self.pending
            if not r or r.peer != peer or r.identity != identity:
                raise Refusal('unknown_approval')
            if r.state != 'prepared':
                raise Refusal('approval_already_used')
            if not isinstance(digest, str) or not hmac.compare_digest(r.digest, digest):
                self._abort('binding_mismatch')
                raise Refusal('binding_mismatch')
            if self.session_live(r.uid) != r.session or not self.peer_live(peer, r.uid):
                self._abort('desktop_not_active')
                raise Refusal('desktop_not_active')
            r.state = 'authenticating'  # Consumed before starting interactive PAM.
            return r

    def finish_authorization(self, r, allowed):
        with self.lock:
            if self.pending is not r or r.state != 'authenticating':
                raise Refusal('approval_no_longer_live')
            if not allowed:
                self._abort('authorization_denied')
                raise Refusal('authorization_denied')
            if self.clock() >= r.deadline or self.session_live(r.uid) != r.session or not self.peer_live(r.peer, r.uid):
                self._abort('expired_or_inactive')
                raise Refusal('expired_or_inactive')
            try:
                self.audit('commit_intent', r, False)  # fsync before any package execution.
            except Exception:
                self._abort('audit_unavailable')
                raise Refusal('audit_unavailable')
            r.state = 'committing'
        try:
            result = r.engine.commit(r.digest)
            if result.get('status') == 'verified' and result.get('digest') != r.digest:
                result = {'status': 'failed', 'reason': 'result_binding_mismatch', 'started': True}
        except Exception:
            result = {'status': 'indeterminate', 'reason': 'worker_disconnected', 'started': True}
        finally:
            try:
                r.engine.close()
            except Exception:
                result = {'status': 'indeterminate', 'reason': 'worker_disconnected', 'started': True}
        with self.lock:
            r.state = result.get('status', 'indeterminate')
            self.last[(r.peer, r.identity)] = result
            # Keep a bounded result set. Missing results must be reported unknown.
            while len(self.last) > 32:
                del self.last[next(iter(self.last))]
            if self.pending is r:
                self.pending = None
            try:
                self.audit(r.state, r, bool(result.get('started')))
            except Exception:
                result = dict(result, audit_unavailable=True)
            return result

    def abort(self, peer, identity):
        with self.lock:
            r = self.pending
            if not r or r.peer != peer or r.identity != identity:
                raise Refusal('unknown_approval')
            if r.state == 'committing':
                raise Refusal('already_executing')
            self._abort('cancelled')

    def expire(self):
        with self.lock:
            r = self.pending
            if r and r.state != 'committing' and (self.clock() >= r.deadline or self.session_live(r.uid) != r.session or not self.peer_live(r.peer, r.uid)):
                self._abort('expired_or_inactive')

    def disconnected(self, peer):
        with self.lock:
            if self.pending and self.pending.peer == peer and self.pending.state != 'committing':
                self._abort('caller_disconnected')
            self.last = {k: v for k, v in self.last.items() if k[0] != peer}

    def _abort(self, reason):
        r = self.pending
        if r:
            self.pending = None
            was_authenticating = r.state == "authenticating"
            r.state = reason
            r.engine.abort()
            if was_authenticating:
                try:
                    self.on_abort(r)
                except Exception:
                    pass
            try:
                self.audit(reason, r, False)
            except Exception:
                pass


def validate_reply(reply, requested, operation="install"):
    if len(json.dumps(reply)) > 64 * 1024 or reply.get('status') != 'prepared':
        raise Refusal(reply.get('reason', 'preparation_failed'))
    plan = reply.get('plan')
    if not isinstance(plan, dict) or plan.get('version') != (2 if operation == 'remove' else 1) or plan.get('requested') != requested:
        raise Refusal('invalid_prepared_plan')
    if plan.get('operation', 'install') != operation:
        raise Refusal('operation_mismatch')
    packages = plan.get('packages')
    if not isinstance(packages, list) or not 1 <= len(packages) <= 64:
        raise Refusal('plan_too_large')
    names = set()
    for p in packages:
        if not isinstance(p, dict) or not NAME.fullmatch(p.get('name', '')) or p['name'] in names:
            raise Refusal('invalid_prepared_plan')
        names.add(p['name'])
        if p.get('repository') not in ({'installed'} if operation == 'remove' else {'core', 'extra', 'multilib'}) or p.get('architecture') not in {'aarch64', 'x86_64', 'any'} or not HEX.fullmatch(p.get('sha256', '')):
            raise Refusal('invalid_prepared_plan')
        version = p.get('version')
        if not isinstance(version, str) or not 1 <= len(version) <= 160 or any(not 33 <= ord(c) <= 126 for c in version):
            raise Refusal('invalid_prepared_plan')
        for key, bound in [('download_bytes', 2 * 1024**3), ('installed_bytes', 8 * 1024**3)]:
            if type(p.get(key)) is not int or not 0 <= p[key] <= bound:
                raise Refusal('invalid_prepared_plan')
    if operation == 'remove' and (len(packages) != 1 or names != {requested}):
        raise Refusal('unexpected_removal_plan')
    if requested not in names:
        raise Refusal('invalid_prepared_plan')
    for key, bound in [('download_bytes', 2 * 1024**3), ('installed_bytes', 8 * 1024**3)]:
        if type(plan.get(key)) is not int or not 0 <= plan[key] <= bound or plan[key] != sum(p[key] for p in packages):
            raise Refusal('invalid_prepared_plan')
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()
    if not HEX.fullmatch(reply.get('digest', '')) or not hmac.compare_digest(reply['digest'], digest):
        raise Refusal('worker_digest_mismatch')
    return plan, digest
